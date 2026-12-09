"""Recolecta noticias del sistema financiero peruano, las resume con Gemini y las publica.

Lo corre GitHub Actions una vez al día. También se puede correr a mano:
    export GEMINI_API_KEY=...
    pip install -r noticias-financieras/scripts/requirements.txt
    python noticias-financieras/scripts/actualizar_noticias.py

Salidas (en noticias-financieras/data/):
    dias/AAAA-MM-DD.json  -> noticias resumidas de ese día
    indice.json           -> lista de días publicados (lo lee la página)
    busqueda.json         -> índice de búsqueda (titular, entidad, fuente y etiquetas de cada noticia)
    vistos.json           -> enlaces ya procesados (para no repetir)
"""

import html
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser
import requests

sys.stdout.reconfigure(line_buffering=True)  # que el log de Actions muestre cada paso al momento

AQUI = Path(__file__).resolve().parent
DATA = AQUI.parent / "data"
DIAS = DATA / "dias"
INDICE = DATA / "indice.json"
VISTOS = DATA / "vistos.json"
BUSQUEDA = DATA / "busqueda.json"
LIMA = ZoneInfo("America/Lima")

HORAS_ATRAS = 36            # ventana de recolección
MAX_CANDIDATAS = 30         # notas que se envían a Gemini
TANDA = 10                  # notas por petición a Gemini
MAX_NOTICIAS = 10           # notas publicadas por día
CARACTERES_POR_NOTA = 1800  # texto de cada nota que se envía a Gemini (inicio de la nota)
DIAS_VISTOS = 45
# Modelos preferidos si no se puede consultar la lista (el script descubre los disponibles solo)
MODELOS = [m for m in [os.getenv("GEMINI_MODEL"), "gemini-3.5-flash-lite", "gemini-3.8-flash",
                       "gemini-flash-lite-latest", "gemini-flash-latest"] if m]
UA = "Mozilla/5.0 (compatible; PulsoFinanciero/1.0; +https://jeduardodiazleon.github.io/apps/)"

CATEGORIAS = {
    "credito": "Crédito", "microfinanzas": "Microfinanzas", "calidad": "Calidad de cartera",
    "solvencia": "Solvencia y capital", "rentabilidad": "Rentabilidad", "fondeo": "Depósitos y fondeo",
    "regulacion": "Regulación", "innovacion": "Innovación y digital", "pagos": "Sistema de pagos",
    "inclusion": "Inclusión financiera", "mercado": "Mercado de capitales", "politica_monetaria": "Política monetaria",
    "pensiones_seguros": "Pensiones y seguros", "internacional": "Internacional",
}
ENTIDADES = ["Banca", "Cajas municipales", "Cajas rurales", "Financieras", "Cooperativas", "SBS", "BCRP",
             "Fintech", "AFP y seguros", "Estado", "Sistema financiero"]

# Filtro previo barato (antes de gastar IA): términos del sistema financiero
CLAVE = re.compile(r"\b(" + "|".join([
    r"bancos?", r"banca", r"bancari\w+", r"sbs", r"superintendencia", r"bcr\w*", r"banco central",
    r"cajas?", r"cmac", r"crac", r"coopac", r"cooperativas? de ahorro", r"financieras?", r"microfinanc\w+",
    r"cr[eé]ditos?", r"pr[eé]stamos?", r"morosidad", r"mora", r"cartera", r"dep[oó]sitos?", r"ahorros?",
    r"tasas? de inter[eé]s", r"tasa de referencia", r"encaje", r"liquidez", r"solvencia", r"utilidades",
    r"fintech", r"billeteras? digitales?", r"yape", r"plin", r"pagos? digitales?", r"tarjetas? de cr[eé]dito",
    r"inclusi[oó]n financiera", r"bancarizaci[oó]n", r"finanzas abiertas", r"factoring", r"leasing",
    r"bonos?", r"emisi[oó]n", r"bvl", r"bolsa de valores", r"smv", r"cofide", r"fogapi", r"mivivienda",
    r"afp", r"seguros?", r"aseguradoras?", r"hipotecari\w+", r"reprogramaci\w+", r"mypes?",
    r"bcp", r"bbva", r"interbank", r"scotiabank", r"mibanco",
]) + r")\b", re.I)
EXCLUIR = re.compile(r"precio del d[oó]lar hoy|tipo de cambio (hoy|baj[oó] hoy|subi[oó] hoy)|"
                     r"a cu[aá]nto est[aá] el tipo de cambio|en cu[aá]nto cerr[oó] el d[oó]lar|"
                     r"hor[oó]scopo|resultados? de la loter", re.I)


def limpiar_html(texto: str) -> str:
    texto = re.sub(r"(?is)<(script|style|figure|iframe).*?</\1>", " ", texto or "")
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = html.unescape(texto)
    return re.sub(r"\s+", " ", texto).strip()


def normalizar(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return re.sub(r"[^a-z0-9 ]", "", "".join(c for c in t if not unicodedata.combining(c)))


def recolectar(fuentes: list[dict], vistos: set[str]) -> list[dict]:
    limite = datetime.now(timezone.utc) - timedelta(hours=HORAS_ATRAS)
    notas, titulos = [], set()
    for f in fuentes:
        try:
            r = requests.get(f["url"], headers={"User-Agent": UA}, timeout=40)
            r.raise_for_status()
            feed = feedparser.parse(r.content)
        except Exception as e:
            print(f"  ! {f['nombre']} ({f['url']}): {e}")
            continue
        n = 0
        for e in feed.entries:
            link = (e.get("link") or "").split("?")[0]
            fecha = e.get("published_parsed") or e.get("updated_parsed")
            if not link or not fecha or link in vistos:
                continue
            publicado = datetime(*fecha[:6], tzinfo=timezone.utc)
            if publicado < limite:
                continue
            titulo = limpiar_html(e.get("title", ""))
            clave_t = normalizar(titulo)[:80]
            if clave_t in titulos or EXCLUIR.search(titulo):
                continue
            cuerpo = ""
            if e.get("content"):
                cuerpo = limpiar_html(e.content[0].get("value", ""))
            resumen = limpiar_html(e.get("summary", ""))
            texto = cuerpo if len(cuerpo) > len(resumen) else resumen
            if not CLAVE.search(f"{titulo} {texto[:1500]}"):
                continue
            titulos.add(clave_t)
            notas.append({"titulo": titulo, "texto": texto[:CARACTERES_POR_NOTA], "url": link,
                          "fuente": f["nombre"], "publicado": publicado.isoformat()})
            n += 1
        print(f"  {f['nombre']}: {n} candidatas")
    # Las que más mencionan términos financieros primero
    notas.sort(key=lambda x: len(CLAVE.findall(x["titulo"] + " " + x["texto"][:1500])), reverse=True)
    return notas[:MAX_CANDIDATAS]


ESQUEMA = {
    "type": "OBJECT",
    "properties": {
        "panorama": {"type": "STRING"},
        "noticias": {"type": "ARRAY", "items": {
            "type": "OBJECT",
            "properties": {
                "id": {"type": "INTEGER"},
                "titulo": {"type": "STRING"},
                "resumen": {"type": "STRING"},
                "dato_cifra": {"type": "STRING"},
                "dato_contexto": {"type": "STRING"},
                "categorias": {"type": "ARRAY", "items": {"type": "STRING", "enum": list(CATEGORIAS)}},
                "entidad": {"type": "STRING", "enum": ENTIDADES},
                "importancia": {"type": "INTEGER"},
                "etiquetas": {"type": "ARRAY", "items": {"type": "STRING"}},
            },
            "required": ["id", "titulo", "resumen", "dato_cifra", "dato_contexto", "categorias", "entidad", "importancia"],
        }},
    },
    "required": ["panorama", "noticias"],
}


FORMATO = """Responde SOLO con JSON válido, sin texto adicional, con esta forma:
{"noticias": [{"id": 0, "titulo": "...", "resumen": "...", "dato_cifra": "...", "dato_contexto": "...",
  "categorias": ["credito"], "entidad": "Banca", "importancia": 4, "etiquetas": ["..."]}]}"""


def prompt(notas: list[dict], base: int = 0, maximo: int = 5) -> str:
    bloques = "\n\n".join(
        f"[{base + i}] FUENTE: {n['fuente']}\nTÍTULO: {n['titulo']}\nTEXTO: {n['texto']}" for i, n in enumerate(notas))
    return f"""Eres analista del sistema financiero peruano y preparas un boletín diario breve.

Abajo hay {len(notas)} notas de prensa numeradas. Elige como máximo {maximo} que traten del SISTEMA FINANCIERO PERUANO:
banca, cajas municipales y rurales, financieras, cooperativas (Coopac), fintech, pagos digitales, SBS, BCRP (política
monetaria, crédito, liquidez), crédito, morosidad, depósitos, solvencia, rentabilidad, inclusión financiera, regulación
financiera, mercado de capitales local, AFP y seguros cuando afecten al sistema. Descarta otros sectores (minería,
consumo, retail, política general), notas de servicio sin datos y publicidad. Si dos notas cuentan lo mismo, elige una.
Si ninguna califica, devuelve {{"noticias": []}}.

Para cada nota elegida:
- id: el número entre corchetes.
- titulo: titular informativo en español, máx. 110 caracteres, con la cifra principal si existe. Sin preguntas.
- resumen: 2 o 3 oraciones (45 a 75 palabras): qué pasó, cifras clave y por qué importa. Con tus palabras, sin copiar
  frases de la nota y sin agregar datos que no estén en el texto.
- dato_cifra: la cifra más relevante con su unidad (ej. "11,6%", "S/ 3 000 millones"), o "".
- dato_contexto: 2 a 5 palabras que expliquen esa cifra, o "".
- categorias: 1 o 2 de: {", ".join(CATEGORIAS)}.
- entidad: una de: {", ".join(ENTIDADES)}.
- importancia: 1 a 5 (5 = muy relevante para quien sigue el sistema financiero).
- etiquetas: hasta 4 palabras clave cortas.
Usa formato numérico peruano (S/ 1 200 millones, 11,6%).

{FORMATO}

NOTAS:
{bloques}"""


def pedir(texto: str, modelo: str, clave: str, espera: int, pensar_poco: bool = True) -> dict:
    config = {"temperature": 0.2, "responseMimeType": "application/json"}
    if pensar_poco:  # respuestas rápidas: razonamiento mínimo
        config["thinkingConfig"] = {"thinkingLevel": "low"}
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
        headers={"x-goog-api-key": clave, "Content-Type": "application/json"},
        json={"contents": [{"role": "user", "parts": [{"text": texto}]}], "generationConfig": config},
        timeout=espera)
    if r.status_code == 400 and pensar_poco and "think" in r.text.lower():
        return pedir(texto, modelo, clave, espera, pensar_poco=False)  # el modelo no admite ese ajuste
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:300]}")
    partes = r.json()["candidates"][0]["content"]["parts"]
    t = "".join(p.get("text", "") for p in partes if not p.get("thought")).strip()
    t = re.sub(r"^```(?:json)?|```$", "", t).strip()
    return json.loads(t)


def modelos_disponibles(clave: str) -> list[str]:
    """Pregunta a Gemini qué modelos 'flash' hay para esta clave, del más rápido al más capaz."""
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                         headers={"x-goog-api-key": clave}, timeout=30)
        r.raise_for_status()
        nombres = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                   if "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception as e:
        print(f"  ! No se pudo listar modelos ({type(e).__name__}); uso la lista fija")
        return MODELOS
    def version(n):
        v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return float(v.group(1)) if v else 0.0
    flash = [n for n in nombres if "flash" in n and not re.search(r"image|tts|audio|live|exp|preview|thinking", n)]
    lite = sorted([n for n in flash if "lite" in n], key=version, reverse=True)
    normal = sorted([n for n in flash if "lite" not in n], key=version, reverse=True)
    lista = ([os.getenv("GEMINI_MODEL")] if os.getenv("GEMINI_MODEL") else []) + lite + normal
    print(f"  Modelos flash disponibles: {', '.join(lista[:6]) or 'ninguno'}")
    return lista or MODELOS


def elegir_modelo(clave: str) -> str:
    """Prueba rápida: qué modelo responde con esta clave y en cuánto tiempo."""
    for modelo in modelos_disponibles(clave)[:5]:
        t0 = time.time()
        try:
            pedir('Responde exactamente {"ok": true}', modelo, clave, 60)
            print(f"  Prueba de Gemini: {modelo} respondió en {time.time() - t0:.1f} s")
            return modelo
        except Exception as e:
            print(f"  Prueba de Gemini: {modelo} falló tras {time.time() - t0:.1f} s -> {type(e).__name__}: {str(e)[:250]}")
    sys.exit("Ningún modelo de Gemini respondió. Revisa la clave GEMINI_API_KEY (debe ser de aistudio.google.com/apikey).")


def llamar_gemini(notas: list[dict]) -> dict:
    clave = os.environ.get("GEMINI_API_KEY")
    if not clave:
        sys.exit("Falta el secreto GEMINI_API_KEY.")
    modelo = elegir_modelo(clave)
    elegidas = []
    for base in range(0, len(notas), TANDA):
        grupo = notas[base:base + TANDA]
        for intento in range(3):
            t0 = time.time()
            try:
                res = pedir(prompt(grupo, base), modelo, clave, 120)
                n = [x for x in res.get("noticias", []) if isinstance(x, dict)]
                print(f"  Tanda {base // TANDA + 1}: {len(n)} elegidas ({time.time() - t0:.0f} s)")
                elegidas += n
                break
            except Exception as e:
                print(f"  ! Tanda {base // TANDA + 1}, intento {intento + 1}: {type(e).__name__}: {str(e)[:250]}")
                time.sleep(15 * (intento + 1))
    if not elegidas:
        sys.exit("Gemini no devolvió noticias en ninguna tanda.")
    elegidas.sort(key=lambda x: -int(x.get("importancia", 3) or 3))
    elegidas = elegidas[:MAX_NOTICIAS]
    # Panorama del día a partir de lo elegido (petición corta)
    panorama = ""
    try:
        lista = "\n".join(f"- {x.get('titulo', '')}" for x in elegidas)
        r = pedir('Con estos titulares del sistema financiero peruano de hoy, escribe un panorama de 2 oraciones '
                  '(máx. 55 palabras). Responde SOLO JSON: {"panorama": "..."}\n' + lista, modelo, clave, 60)
        panorama = r.get("panorama", "")
    except Exception as e:
        print(f"  ! Panorama: {type(e).__name__}")
    return {"panorama": panorama, "noticias": elegidas}


def validar(res: dict, notas: list[dict], fecha: str) -> dict:
    vistos_id, salida = set(), []
    for n in res.get("noticias", []):
        i = n.get("id")
        if isinstance(i, str) and i.strip().isdigit():
            i = int(i)
        if not isinstance(i, int) or not 0 <= i < len(notas) or i in vistos_id:
            continue
        if not str(n.get("titulo", "")).strip() or not str(n.get("resumen", "")).strip():
            continue
        vistos_id.add(i)
        src = notas[i]
        cats = [c for c in (n.get("categorias") or []) if c in CATEGORIAS][:2] or ["regulacion"]
        salida.append({
            "id": f"{fecha}-{len(salida) + 1:02d}",
            "titulo": str(n.get("titulo", "")).strip()[:140],
            "resumen": str(n.get("resumen", "")).strip(),
            "dato_cifra": (n.get("dato_cifra") or "").strip()[:30],
            "dato_contexto": (n.get("dato_contexto") or "").strip()[:60] if n.get("dato_cifra") else "",
            "categorias": cats,
            "entidad": n.get("entidad") if n.get("entidad") in ENTIDADES else "Sistema financiero",
            "importancia": max(1, min(5, int(n.get("importancia") or 3))),
            "etiquetas": [str(e).strip() for e in (n.get("etiquetas") or []) if str(e).strip()][:4],
            "fuente": src["fuente"],          # siempre de la fuente real, nunca de la IA
            "url": src["url"],
            "publicado": src["publicado"],
        })
    salida.sort(key=lambda x: -x["importancia"])
    return {"panorama": (res.get("panorama") or "").strip(), "noticias": salida[:MAX_NOTICIAS]}


def construir_indices() -> list[dict]:
    """Escribe indice.json (lista de días) y busqueda.json (una línea corta por noticia)."""
    dias, busqueda = [], []
    for p in sorted(DIAS.glob("*.json"), reverse=True):
        d = json.loads(p.read_text(encoding="utf-8"))
        dias.append({"fecha": d["fecha"], "n": len(d["noticias"]), "panorama": d.get("panorama", ""),
                     "categorias": sorted({c for n in d["noticias"] for c in n["categorias"]})})
        for n in d["noticias"]:
            # [id, titular, entidad, fuente, etiquetas, categorías]
            busqueda.append([n["id"], n["titulo"], n["entidad"], n["fuente"],
                             " · ".join(n.get("etiquetas", [])), " ".join(n["categorias"])])
    ahora = datetime.now(LIMA).strftime("%Y-%m-%d %H:%M")
    INDICE.write_text(json.dumps({"actualizado": ahora, "categorias": CATEGORIAS, "dias": dias},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    BUSQUEDA.write_text(json.dumps(busqueda, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return dias


def main():
    DIAS.mkdir(parents=True, exist_ok=True)
    hoy = datetime.now(LIMA).strftime("%Y-%m-%d")
    vistos = json.loads(VISTOS.read_text(encoding="utf-8")) if VISTOS.exists() else {}
    corte = (datetime.now(LIMA) - timedelta(days=DIAS_VISTOS)).strftime("%Y-%m-%d")
    vistos = {u: d for u, d in vistos.items() if d >= corte}

    fuentes = json.loads((AQUI / "fuentes.json").read_text(encoding="utf-8"))["fuentes"]
    print("Recolectando…")
    notas = recolectar(fuentes, set(vistos))
    print(f"{len(notas)} candidatas tras el filtro")

    if notas:
        res = validar(llamar_gemini(notas), notas, hoy)
        for n in notas:  # todas las revisadas cuentan como vistas, se publiquen o no
            vistos[n["url"]] = hoy
    else:
        res = {"panorama": "", "noticias": []}

    # Si ya hay un archivo de hoy (segunda corrida), se suman las nuevas
    archivo = DIAS / f"{hoy}.json"
    if archivo.exists():
        previo = json.loads(archivo.read_text(encoding="utf-8"))
        urls = {n["url"] for n in previo["noticias"]}
        extra = [n for n in res["noticias"] if n["url"] not in urls]
        for k, n in enumerate(extra, start=len(previo["noticias"]) + 1):
            n["id"] = f"{hoy}-{k:02d}"
        res = {"panorama": previo.get("panorama") or res["panorama"],
               "noticias": sorted(previo["noticias"] + extra, key=lambda x: -x["importancia"])}

    if res["noticias"]:
        res.update({"fecha": hoy, "generado": datetime.now(LIMA).strftime("%Y-%m-%d %H:%M")})
        archivo.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    VISTOS.write_text(json.dumps(vistos, ensure_ascii=False, indent=0), encoding="utf-8")

    dias = construir_indices()
    print(f"Publicadas hoy: {len(res['noticias'])} | días en el índice: {len(dias)}")


if __name__ == "__main__":
    if "--solo-indices" in sys.argv:
        construir_indices()
    else:
        main()
