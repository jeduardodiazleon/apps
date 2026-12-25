"""Arma el guion del video a partir de las noticias de un día.

Usa Gemini (la misma clave que la rutina de noticias). Si Gemini falla, arma un guion
sencillo directamente con los resúmenes, para que el video salga igual.
Después pasa todo el texto hablado por `para_hablar()`, que escribe cifras y siglas
tal como deben pronunciarse.
"""

import json
import os
import re
import sys
from pathlib import Path

from num2words import num2words

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

MAX_NOTICIAS = None  # None = todas las noticias del día

DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]

# Siglas que el modelo de voz lee mal: cómo deben sonar.
# Se escriben como una sola palabra (sin comas) para que se lean rápido; elegido a oído el 16/12/2026.
SIGLAS = {
    "BCRP": "Banco Central de Reserva", "BCR": "Banco Central", "CTS": "cetéese",
    "AFP": "aefepé", "AFPs": "aefepés", "SBS": "esebéese", "ONP": "oenepé",
    "SMV": "esemeúve", "PBI": "pebeí", "IGV": "igeúve", "MEF": "mef",
    "BVL": "Bolsa de Valores de Lima", "FED": "Reserva Federal", "Fed": "Reserva Federal",
    "EE.UU.": "Estados Unidos", "EEUU": "Estados Unidos", "UIT": "uité", "FMI": "efemeí",
    "Mype": "mype", "MYPE": "mype", "mypes": "mypes", "MYPES": "mypes",
}

TEMAS = {"credito": "Crédito", "microfinanzas": "Microfinanzas", "calidad": "Morosidad", "solvencia": "Solvencia",
         "rentabilidad": "Utilidades", "fondeo": "Depósitos", "regulacion": "Regulación", "innovacion": "Innovación",
         "pagos": "Pagos digitales", "inclusion": "Inclusión", "mercado": "Mercados", "politica_monetaria": "Tasa del BCRP",
         "pensiones_seguros": "AFP y seguros", "internacional": "Internacional"}

NUM = r"(?:\d{1,3}(?:[ .]\d{3})+(?:,\d+)?|\d+(?:,\d+)?)"


def palabras(n: str) -> str:
    """'3,478' -> 'tres coma cuatro siete ocho'; '6,3' -> 'seis coma tres'; '1 200' -> 'mil doscientos'."""
    n = n.replace(" ", "").replace(".", "")
    if "," in n:
        ent, dec = n.split(",", 1)
        e = num2words(int(ent), lang="es")
        if len(dec) <= 2 and not dec.startswith("0"):
            d = num2words(int(dec), lang="es")
        else:
            d = " ".join(num2words(int(c), lang="es") for c in dec)
        return f"{e} coma {d}"
    return num2words(int(n), lang="es")


def para_hablar(t: str) -> str:
    """Texto listo para el modelo de voz: sin cifras ni siglas difíciles."""
    for s, v in sorted(SIGLAS.items(), key=lambda x: -len(x[0])):
        t = re.sub(rf"(?<![\wÁÉÍÓÚáéíóúñÑ]){re.escape(s)}(?![\wÁÉÍÓÚáéíóúñÑ])", v, t)
    escala = r"(\s+(?:mil\s+)?millones|\s+mil\s+millones|\s+mil|\s+billones)?"
    def moneda(m, nombre):
        num, esc = m.group(1), (m.group(2) or "")
        if esc.strip():
            return f"{palabras(num)}{esc} de {nombre}"
        return f"{palabras(num)} {nombre}"
    t = re.sub(rf"S/\.?\s*({NUM}){escala}", lambda m: moneda(m, "soles"), t)
    t = re.sub(rf"(?:US\$|USD|\$)\s*({NUM}){escala}", lambda m: moneda(m, "dólares"), t)
    t = re.sub(rf"({NUM})\s*%", lambda m: f"{palabras(m.group(1))} por ciento", t)
    t = re.sub(rf"({NUM})\s*(pbs|pb)\b", lambda m: f"{palabras(m.group(1))} puntos básicos", t)
    t = re.sub(NUM, lambda m: palabras(m.group(0)), t)
    t = t.replace("&", " y ").replace("S/", "soles").replace("  ", " ")
    return t.strip()


def fecha_larga(fecha: str) -> tuple[str, str]:
    """'2026-12-11' -> ('viernes once de diciembre', 'Viernes 11 de diciembre de 2026')."""
    from datetime import date
    d = date.fromisoformat(fecha)
    dia = DIAS_SEMANA[d.weekday()]
    hablada = f"{dia} {num2words(d.day, lang='es')} de {MESES[d.month - 1]}"
    escrita = f"{dia.capitalize()} {d.day} de {MESES[d.month - 1]} de {d.year}"
    return hablada, escrita


def elegir(noticias: list[dict]) -> list[dict]:
    orden = sorted(noticias, key=lambda n: -int(n.get("importancia", 3) or 3))
    return orden if MAX_NOTICIAS is None else orden[:MAX_NOTICIAS]


PROMPT = """Eres el guionista de "Pulso Financiero", un resumen diario en video (vertical)
de TODAS las noticias del sistema financiero peruano. Lo narra una sola voz, en español del Perú,
cercana y clara, como un noticiero breve. Escribe a partir SOLO de estos datos; no inventes
cifras ni hechos, no opines y no des recomendaciones de inversión propias.

Para cada noticia devuelve:
- "titulo": titular corto para pantalla (máx. 48 caracteres).
- "cifra": el dato más llamativo para mostrar en grande, tal como aparece en la noticia
  (ej. "4,5%", "S/ 3,478", "31 DIC", "S/ 1 200 mill."). Máx. 9 caracteres. Si no hay cifra, una palabra clave corta en mayúsculas.
- "cifra_etiqueta": qué es esa cifra (máx. 34 caracteres).
- "dato_titulo": etiqueta del segundo dato (máx. 32 caracteres) o "" si no hay.
- "dato": segundo dato o contexto clave para pantalla (máx. 70 caracteres).
- "narracion": {frases} frases cortas (máx. 28 palabras cada una) para leer en voz alta.
  La primera frase presenta el tema ("Empezamos con...", "Atención si...", "Y cerramos con...", según el orden).
  Puedes usar cifras con formato peruano (4,5%; S/ 3,478); evita siglas poco conocidas o explícalas.

Además:
- "temas": una etiqueta muy corta (máx. 18 caracteres) por noticia, en el mismo orden ({n} en total).

Responde SOLO con JSON: {{"temas": [...], "noticias": [{{"titulo":..., "cifra":..., "cifra_etiqueta":..., "dato_titulo":..., "dato":..., "narracion": [...]}}]}}
Las noticias deben ir en el mismo orden y ser exactamente {n}.

NOTICIAS:
{bloques}"""


def con_gemini(elegidas: list[dict]) -> dict | None:
    clave = os.environ.get("GEMINI_API_KEY")
    if not clave:
        print("  (sin GEMINI_API_KEY: uso el guion simple)")
        return None
    try:
        from actualizar_noticias import elegir_modelo, pedir
        modelo = elegir_modelo(clave)
        bloques = "\n\n".join(f"[{i + 1}] {n['titulo']}\n{n['resumen']}\nFuente: {n.get('fuente', '')}"
                              for i, n in enumerate(elegidas))
        for intento in range(3):
            try:
                fr = "2 a 4" if len(elegidas) <= 3 else ("2 a 3" if len(elegidas) <= 6 else "2")
                r = pedir(PROMPT.format(n=len(elegidas), frases=fr, bloques=bloques), modelo, clave, 120)
                if len(r.get("noticias", [])) == len(elegidas) and all(x.get("narracion") for x in r["noticias"]):
                    return r
                print("  ! Gemini devolvió un guion incompleto; reintento")
            except Exception as e:
                print(f"  ! Gemini, intento {intento + 1}: {type(e).__name__}: {str(e)[:200]}")
    except SystemExit as e:
        print(f"  ! {e}")
    return None


def frases(texto: str) -> list[str]:
    return [f.strip() for f in re.split(r"(?<=[.!?])\s+", texto) if f.strip()]


def simple(elegidas: list[dict]) -> dict:
    """Guion de respaldo sin IA: titular + resumen recortado."""
    ordinales = ["Primera", "Segunda", "Tercera", "Cuarta", "Quinta", "Sexta", "Séptima", "Octava", "Novena", "Décima"]
    entradas = [f"{o} noticia:" for o in ordinales]
    out = {"temas": [], "noticias": []}
    for i, n in enumerate(elegidas):
        cifra = re.search(rf"(S/\s*{NUM}|US\$\s*{NUM}|{NUM}\s*%)", n["titulo"] + " " + n["resumen"])
        fr = frases(n["resumen"])[:2]
        cat = (n.get("categorias") or [""])[0]
        tema = TEMAS.get(cat) or (n.get("entidad") or f"Noticia {i + 1}")[:18]
        if tema in out["temas"]:  # evita repetir la misma etiqueta en la intro
            tema = (n.get("entidad") or f"Noticia {i + 1}")[:18]
        out["temas"].append(tema)
        out["noticias"].append({
            "titulo": n["titulo"],
            "cifra": cifra.group(0) if cifra else (n.get("entidad", "HOY")[:9].upper()),
            "cifra_etiqueta": n.get("entidad", ""),
            "dato_titulo": "", "dato": "",
            "narracion": [f"{'Y por último:' if i == len(elegidas) - 1 and i > 0 else (entradas[i] if i < len(entradas) else 'Otra noticia:')} {fr[0]}"] + fr[1:],
        })
    return out


def armar(dia: dict, fecha: str, tema=None) -> dict:
    elegidas = elegir(dia["noticias"])
    g = con_gemini(elegidas) or simple(elegidas)
    hablada, escrita = fecha_larga(fecha)
    escenas = [{"escena": "intro", "frases": [
        "Hola, ¿qué tal? Bienvenidos a Pulso Financiero, el resumen de las noticias económicas del Perú.",
        f"Hoy, {hablada}, te traemos {num2words(len(elegidas), lang='es')} noticias clave."]}]
    for i, (n, x) in enumerate(zip(elegidas, g["noticias"])):
        escenas.append({"escena": f"noticia{i + 1}", "frases": x["narracion"], "pantalla": {
            "titulo": x.get("titulo") or n["titulo"], "cifra": x.get("cifra", ""),
            "cifra_etiqueta": x.get("cifra_etiqueta", ""), "dato_titulo": x.get("dato_titulo", ""),
            "dato": x.get("dato", ""), "categorias": n.get("categorias", []), "entidad": n.get("entidad", ""),
            "fuente": n.get("fuente", ""), "url": n.get("url", "")}})
    escenas.append({"escena": "apoyo", "frases": [
        "Este boletín es gratuito y se mantiene con aportes voluntarios. Si te sirve, puedes apoyarlo "
        "escaneando los códigos en pantalla, con Yape, Revolut o PayPal."]})
    escenas.append({"escena": "cierre", "frases": [
        "Eso es todo por hoy. Recuerda que esta información es referencial y no es asesoría financiera.",
        "Si te gustó este resumen, suscríbete y nos vemos en el próximo. ¡Hasta pronto!"]})
    if tema == "navidad":  # solo cambian el saludo y la despedida; las noticias quedan igual
        escenas[0]["frases"][0] = ("Hola, ¿qué tal? ¡Feliz Navidad! Bienvenidos a esta edición navideña de "
                                   "Pulso Financiero, el resumen de las noticias económicas del Perú.")
        escenas[-1]["frases"][-1] = ("Si te gustó este resumen, suscríbete. ¡Feliz Navidad para ti y tu familia, "
                                     "y nos vemos en el próximo!")
    for e in escenas:
        e["texto_original"] = list(e["frases"])
        e["frases"] = [para_hablar(f) for f in e["frases"]]
    temas = (g.get("temas") or [])[:len(elegidas)]
    return {"fecha": fecha, "fecha_escrita": escrita, "temas": temas, "escenas": escenas}


if __name__ == "__main__":
    fecha = sys.argv[1]
    dia = json.load(open(Path(__file__).resolve().parent.parent / "data" / "dias" / f"{fecha}.json"))
    salida = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(f"guion_{fecha}.json")
    salida.write_text(json.dumps(armar(dia, fecha), ensure_ascii=False, indent=1))
    print(f"Guion guardado en {salida}")
