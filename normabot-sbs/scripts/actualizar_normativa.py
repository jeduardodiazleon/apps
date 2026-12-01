#!/usr/bin/env python3
"""
Actualiza la base de conocimiento del bot a partir del Compendio de Normas SBS.

Fuente: https://www.sbs.gob.pe/app/pp/INT_CN/Paginas/Busqueda/BusquedaCompendio.aspx

Pasos:
  1. Selecciona el sistema (por defecto SF - Sistema Financiero) en el compendio.
  2. Recorre todos los temas y recoge las normas asociadas (número, sumilla, fecha, normaId).
  3. Abre la ficha de cada norma (estado, versión, fechas, enlace al PDF).
  4. Descarga el PDF (con caché), extrae el texto y lo divide en fragmentos por artículo.
  5. Escribe data/catalogo.json, data/fragmentos.json y data/meta.json.

Uso:
  pip install -r scripts/requirements.txt
  python scripts/actualizar_normativa.py                 # SF completo
  python scripts/actualizar_normativa.py --sistemas SF COOPAC
  python scripts/actualizar_normativa.py --solo-catalogo # sin descargar PDFs
  python scripts/actualizar_normativa.py --incluir-no-vigentes
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://www.sbs.gob.pe/app/pp/INT_CN/Paginas/Busqueda/"
URL_COMPENDIO = BASE + "BusquedaCompendio.aspx"
URL_DETALLE = BASE + "BusquedaPortal.aspx?normaId={id}"

# Valor e índice de cada sistema en el combo "Sistema/Compendio" (verificado en la web de la SBS).
SISTEMAS = {
    "SF": (1, "SF - Sistema Financiero"),
    "SS": (2, "SS - Sistema de Seguros"),
    "SPP": (3, "SPP - Sistema Privado de Pensiones"),
    "LA/FT_SBS": (4, "LA/FT_SBS - Sujetos Obligados supervisados por la SBS"),
    "LA/FT_superv": (5, "LA/FT_superv - Organismos supervisores de sujetos obligados"),
    "COOPAC": (6, "COOPAC - Cooperativas de Ahorro y Crédito"),
    "AFOCAT": (7, "AFOCAT"),
    "Otros": (8, "Otros"),
    "LA/FT_grles": (9, "LA/FT_grles - Normas Generales"),
    "LA/FT_UIF": (10, "LA/FT_UIF - Sujetos Obligados supervisados por la UIF"),
    "LA/FT_otros": (11, "LA/FT_otros - Sujetos Obligados supervisados por otros supervisores"),
}
COMBO = "ctl00$ContentPlaceHolder1$rcbCompendio"
COMBO_STATE = "ctl00_ContentPlaceHolder1_rcbCompendio_ClientState"

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
CACHE = RAIZ / ".cache_pdfs"

PAUSA = 1.5                     # segundos entre consultas a la SBS (evita el bloqueo anti-robots)
MAX_BYTES_ARCHIVO = 20_000_000  # ~20 MB por archivo de fragmentos
TAM_FRAGMENTO = 1800   # caracteres aprox. por fragmento
SOLAPE = 200

sesion = requests.Session()
sesion.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "es-PE,es;q=0.9",
})


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def pedir(metodo: str, url: str, reintentos: int = 5, **kw) -> requests.Response:
    for i in range(reintentos):
        try:
            r = sesion.request(metodo, url, timeout=90, **kw)
            r.raise_for_status()
            time.sleep(PAUSA)
            return r
        except requests.RequestException as e:
            codigo = getattr(getattr(e, "response", None), "status_code", None)
            # 403/429 = la protección anti-robots de la SBS pide bajar el ritmo: se espera bastante más
            espera = (45 * (i + 1)) if codigo in (403, 429) else 5 * (i + 1)
            log(f"  ! {e} — reintento en {espera}s")
            time.sleep(espera)
    raise RuntimeError(f"No se pudo acceder a {url}")


def ocultos(soup: BeautifulSoup) -> dict:
    return {i.get("name"): i.get("value", "") for i in soup.select("input[type=hidden]") if i.get("name")}


def limpiar(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


# ---------------------------------------------------------------- 1-2. Catálogo
def normas_de_sistema(clave: str) -> dict[str, dict]:
    indice, texto = SISTEMAS[clave]
    soup = BeautifulSoup(pedir("GET", URL_COMPENDIO).text, "lxml")

    datos = ocultos(soup)
    datos.update({
        "__EVENTTARGET": COMBO,
        "__EVENTARGUMENT": json.dumps({"Command": "Select", "Index": indice}),
        COMBO: texto,
        COMBO_STATE: json.dumps({"logEntries": [], "value": clave, "text": texto, "enabled": True,
                                  "checkedIndices": [], "checkedItemsTextOverflows": False}),
    })
    soup = BeautifulSoup(pedir("POST", URL_COMPENDIO, data=datos).text, "lxml")
    temas = [(a["id"], limpiar(a.get_text())) for a in soup.select("a[id*=LinkButtonTemas]")]
    log(f"[{clave}] {len(temas)} temas")
    base = ocultos(soup)

    normas: dict[str, dict] = {}
    for n, (id_html, tema) in enumerate(temas, 1):
        datos = dict(base)
        datos.update({"__EVENTTARGET": id_html.replace("_", "$"), "__EVENTARGUMENT": "", COMBO: texto})
        s = BeautifulSoup(pedir("POST", URL_COMPENDIO, data=datos).text, "lxml")
        cuenta = 0
        for a in s.select("a[href*='normaId=']"):
            m = re.search(r"normaId=(\d+)", a["href"])
            tr = a.find_parent("tr")
            if not m or tr is None:
                continue
            celdas = [limpiar(td.get_text()) for td in tr.find_all("td", recursive=False)]
            nid = m.group(1)
            reg = normas.setdefault(nid, {
                "id": nid,
                "norma": celdas[0] if celdas else limpiar(a.get_text()),
                "sumilla": celdas[1] if len(celdas) > 1 else "",
                "fecha_emision": celdas[2] if len(celdas) > 2 else "",
                "sistemas_compendio": [],
                "temas": [],
            })
            if tema not in reg["temas"]:
                reg["temas"].append(tema)
            if clave not in reg["sistemas_compendio"]:
                reg["sistemas_compendio"].append(clave)
            cuenta += 1
        log(f"  {n:3}/{len(temas)} {tema}: {cuenta}")
    return normas


# ---------------------------------------------------------------- 3. Ficha
def ficha(norma: dict) -> None:
    url = URL_DETALLE.format(id=norma["id"])
    filas = []
    for intento in range(3):
        soup = BeautifulSoup(pedir("GET", url).text, "lxml")
        filas = [tr for tr in soup.find_all("tr")
                 if len(tr.find_all("td", recursive=False)) == 14
                 and limpiar(tr.find_all("td", recursive=False)[1].get_text())]
        if filas:
            break
        # Página sin la tabla de la norma: suele ser la protección anti-robots; se espera y se reintenta
        espera = 45 * (intento + 1)
        log(f"    ! ficha sin datos — reintento en {espera}s")
        time.sleep(espera)
    if not filas:
        raise RuntimeError("la ficha de la norma no tiene datos (se conserva su estado anterior)")
    fila = next((f for f in filas if limpiar(f.find_all("td", recursive=False)[1].get_text()) == norma["norma"]),
                filas[0])
    td = fila.find_all("td", recursive=False)
    c = [limpiar(x.get_text()) for x in td]
    norma.update({
        "norma": c[1] or norma["norma"],
        "version": c[2],
        "sumilla": c[3] or norma["sumilla"],
        "tipo": c[4],
        "estado": c[5],
        "sistemas": c[6],
        "fecha_publicacion": c[7],
        "fecha_emision": c[8] or norma.get("fecha_emision", ""),
    })
    a_pdf = td[10].find("a", href=True)
    norma["_pdf"] = urljoin(url, a_pdf["href"]) if a_pdf else None


# ---------------------------------------------------------------- 4. PDF → texto
MAX_MB_PDF = 40            # PDFs más grandes se omiten
MAX_SEG_LECTURA = 150      # tiempo máximo para leer un PDF
MAX_MEMORIA_LECTURA = 1536  # MB de memoria máximos para leer un PDF

# La lectura de cada PDF corre en un proceso aparte con límite de tiempo y de memoria:
# si un PDF está dañado o es gigantesco, se omite ese PDF y el resto sigue.
LECTOR = r"""
import sys, resource, re
lim = int(sys.argv[3]) * 1024 * 1024
resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
from pypdf import PdfReader
lector = PdfReader(sys.argv[1])
partes = []
for i, p in enumerate(lector.pages):
    if i >= 400:
        break
    try:
        partes.append(p.extract_text() or "")
    except Exception:
        pass
open(sys.argv[2], "w", encoding="utf-8").write("\n".join(partes))
"""


def texto_pdf(norma: dict) -> str:
    if not norma.get("_pdf"):
        log("    (sin PDF en la ficha)")
        norma["_motivo"] = "La ficha de la SBS no tiene enlace a PDF"
        return ""
    CACHE.mkdir(exist_ok=True)
    version = re.sub(r"[^\w.]", "", norma.get("version", "v"))
    archivo_txt = CACHE / f"{norma['id']}_{version}.txt"
    if archivo_txt.exists():
        return archivo_txt.read_text(encoding="utf-8")

    archivo_pdf = CACHE / f"{norma['id']}.pdf"
    log("    descargando PDF…")
    descargado = False
    for intento in range(5):
        try:
            with sesion.get(norma["_pdf"], timeout=(30, 120), stream=True) as r:
                r.raise_for_status()
                total = 0
                with open(archivo_pdf, "wb") as f:
                    for trozo in r.iter_content(256 * 1024):
                        total += len(trozo)
                        if total > MAX_MB_PDF * 1024 * 1024:
                            raise ValueError(f"PDF de más de {MAX_MB_PDF} MB")
                        f.write(trozo)
            time.sleep(PAUSA)
            descargado = True
            break
        except requests.HTTPError as e:
            codigo = e.response.status_code if e.response is not None else None
            if codigo in (403, 429, 500, 502, 503) and intento < 4:
                espera = 45 * (intento + 1)
                log(f"    ! descarga rechazada ({codigo}) — reintento en {espera}s")
                time.sleep(espera)
                continue
            log(f"    ! no se pudo descargar el PDF: {e}")
            norma["_motivo"] = f"No se pudo descargar el PDF ({codigo or 'error'})"
            break
        except Exception as e:
            if intento < 2 and not isinstance(e, ValueError):
                log(f"    ! error de descarga ({type(e).__name__}) — reintento en 20s")
                time.sleep(20)
                continue
            log(f"    ! no se pudo descargar el PDF: {e}")
            norma["_motivo"] = f"No se pudo descargar el PDF ({type(e).__name__})"
            break
    if not descargado:
        norma.setdefault("_motivo", "La SBS siguió rechazando la descarga del PDF (403)")
        archivo_pdf.unlink(missing_ok=True)
        return ""
    if not archivo_pdf.read_bytes()[:5].startswith(b"%PDF"):
        log("    ! la descarga no es un PDF (posible página de error o documento Word)")
        norma["_motivo"] = "La descarga no es un PDF (puede ser un Word o una página de error)"
        archivo_pdf.unlink(missing_ok=True)
        return ""

    log(f"    leyendo PDF ({archivo_pdf.stat().st_size // 1024} KB)…")
    import subprocess
    salida = CACHE / f"{norma['id']}.tmp"
    try:
        subprocess.run([sys.executable, "-c", LECTOR, str(archivo_pdf), str(salida), str(MAX_MEMORIA_LECTURA)],
                       timeout=MAX_SEG_LECTURA, check=True, capture_output=True)
        texto = salida.read_text(encoding="utf-8")
    except subprocess.TimeoutExpired:
        log(f"    ! se omitió: la lectura tardó más de {MAX_SEG_LECTURA} s")
        norma["_motivo"] = "El PDF tardó demasiado en leerse"
        return ""
    except Exception as e:
        log(f"    ! se omitió: no se pudo leer el PDF ({type(e).__name__})")
        norma["_motivo"] = "El PDF está dañado o no se pudo leer"
        return ""
    finally:
        salida.unlink(missing_ok=True)
        archivo_pdf.unlink(missing_ok=True)

    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
    if len(texto) < 200:
        log("    ! el PDF no tiene texto extraíble (posiblemente escaneado)")
        norma["_motivo"] = "El PDF parece escaneado (imagen sin texto)"
        return ""
    archivo_txt.write_text(texto, encoding="utf-8")
    log(f"    {len(texto):,} caracteres extraídos")
    return texto


# Encabezados de primer nivel (agrupan secciones) y de segundo nivel (artículos, numerales en mayúsculas)
PATRON_NIVEL1 = re.compile(
    r"(?im)^[ \t]*((?:cap[íi]tulo|t[íi]tulo|subcap[íi]tulo)\s+[IVXLC\d]+\b[^\n]{0,90}"
    r"|anexo\s+(?:n[°º.]?\s*)?[\w-]{1,6}\b[^\n]{0,70})$"
)
PATRON_NIVEL2 = re.compile(
    r"(?m)^[ \t]*((?i:art[íi]culo)\s+\d+[°º]?(?:\s*-?\s*[A-Z])?\.?[^\n]{0,90}"
    r"|(?i:(?:primera|segunda|tercera|cuarta|quinta|sexta|s[ée]ptima|octava|novena|d[ée]cima)[^\n]{0,15}\.?\s*-)[^\n]{0,80}"
    r"|(?i:disposici[oó]n(?:es)?\s+(?:complementaria|final|transitoria))[^\n]{0,60}"
    r"|\d+(?:\.\d+)*\.?[ \t]+[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 ,;()°º/-]{6,}[^\n]{0,40})$"
)


def fragmentar(texto: str) -> list[tuple[str, str]]:
    """Divide el texto en (etiqueta, contenido), respetando capítulos, artículos y numerales.
    La etiqueta indica dónde está el trozo, p. ej. "CAPÍTULO II … – 3. CLASIFICACIÓN CREDITICIA …"."""
    if not texto:
        return []
    def titulo_n1(m):
        t = limpiar(m.group(1))
        # "CAPÍTULO II" suele llevar su título en la línea siguiente: se agrega si es corta
        if re.fullmatch(r"(?i)(cap[íi]tulo|t[íi]tulo|subcap[íi]tulo)\s+[IVXLC\d]+\.?", t):
            sig = texto[m.end():m.end() + 120].lstrip("\n").split("\n", 1)[0].strip()
            if 3 < len(sig) <= 90 and not sig.endswith("."):
                t = f"{t} {sig}"
        return t
    marcas = [(m.start(), 1, titulo_n1(m)) for m in PATRON_NIVEL1.finditer(texto)]
    marcas += [(m.start(), 2, limpiar(m.group(1))) for m in PATRON_NIVEL2.finditer(texto)]
    marcas.sort()
    cortes: list[tuple[int, str]] = []
    nivel1 = ""
    for pos, nivel, txt in marcas:
        if nivel == 1:
            nivel1 = txt[:70]
            cortes.append((pos, nivel1))
        else:
            cortes.append((pos, (f"{nivel1} – {txt}" if nivel1 else txt)[:120]))
    if not cortes or cortes[0][0] > 0:
        cortes.insert(0, (0, "Considerandos / encabezado"))

    secciones: list[tuple[str, str]] = []
    for i, (ini, etiqueta) in enumerate(cortes):
        fin = cortes[i + 1][0] if i + 1 < len(cortes) else len(texto)
        secciones.append((etiqueta, texto[ini:fin].strip()))

    # Une secciones muy cortas y parte las muy largas
    res: list[tuple[str, str]] = []
    buf_et, buf = "", ""
    for et, sec in secciones:
        if len(buf) + len(sec) < TAM_FRAGMENTO:
            buf_et = buf_et or et
            buf = (buf + "\n" + sec).strip()
            continue
        if buf:
            res.append((buf_et, buf))
        buf_et, buf = et, sec
        while len(buf) > TAM_FRAGMENTO * 1.5:
            # Se corta en el último punto antes del tamaño objetivo; si no hay uno razonable, se corta en seco.
            corte = buf.rfind(". ", TAM_FRAGMENTO // 2, TAM_FRAGMENTO) + 1
            if corte <= SOLAPE * 2:
                corte = TAM_FRAGMENTO
            res.append((buf_et, buf[:corte].strip()))
            buf = buf[corte - SOLAPE:]   # siempre avanza al menos TAM_FRAGMENTO/2 - SOLAPE caracteres
    if buf:
        res.append((buf_et, buf))
    return [(et, limpiar(t)) for et, t in res if len(t) > 80]


# ---------------------------------------------------------------- utilidades compartidas
# (también las usa scripts/reintentar_pendientes.py)
def guardar_fragmentos(fragmentos: list) -> list:
    """Escribe los fragmentos en uno o varios archivos (máx. ~20 MB c/u) y devuelve sus nombres."""
    for viejo in DATA.glob("fragmentos*.json"):
        viejo.unlink()
    archivos, lote, tam = [], [], 0
    for f in fragmentos:
        if tam > MAX_BYTES_ARCHIVO and lote:
            archivos.append(_escribir_lote(lote, len(archivos)))
            lote, tam = [], 0
        lote.append(f)
        tam += len(f["t"].encode("utf-8")) + 60
    if lote or not archivos:
        archivos.append(_escribir_lote(lote, len(archivos)))
    return archivos


def _escribir_lote(lote: list, k: int) -> str:
    nombre = f"fragmentos-{k:03}.json"
    (DATA / nombre).write_text(json.dumps(lote, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return nombre


def cargar_fragmentos() -> list:
    fr = []
    for a in sorted(DATA.glob("fragmentos-*.json")):
        fr.extend(json.loads(a.read_text(encoding="utf-8")))
    return fr


def ahora_lima() -> dt.datetime:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=-5)))


def guardar_pendientes(catalogo: dict, incluir_no_vigentes: bool = False, anteriores: dict | None = None,
                       intentados: set | None = None) -> list:
    """Guarda en data/pendientes.json las normas sin texto, con el motivo, para reintentarlas luego.
    'intentados': ids que se intentaron en esta ejecución (si es None, se consideran todos)."""
    anteriores = anteriores or {}
    lista = []
    for n in catalogo.values():
        if n.get("paginas_indexadas") or not (incluir_no_vigentes or es_vigente(n)):
            continue
        previo = anteriores.get(n["id"], {})
        motivo = n.get("_motivo") or previo.get("motivo") or "Sin texto cargado"
        lista.append({
            "id": n["id"],
            "norma": n.get("norma", ""),
            "sumilla": n.get("sumilla", ""),
            "motivo": motivo,
            # Escaneados o sin PDF no se arreglan reintentando; el resto sí puede funcionar en otro intento
            "reintentable": not any(x in motivo for x in ("escaneado", "no tiene enlace", "no es un PDF")),
            "intentos": previo.get("intentos", 0) + (1 if intentados is None or n["id"] in intentados else 0),
            "ultimo_intento": (ahora_lima().strftime("%d/%m/%Y %H:%M")
                               if intentados is None or n["id"] in intentados else previo.get("ultimo_intento", "")),
            "detalle": URL_DETALLE.format(id=n["id"]),
        })
    lista.sort(key=lambda x: (not x["reintentable"], x["norma"]))
    (DATA / "pendientes.json").write_text(json.dumps({
        "actualizado": ahora_lima().strftime("%d/%m/%Y %H:%M"),
        "total": len(lista),
        "reintentables": sum(1 for x in lista if x["reintentable"]),
        "normas": lista,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return lista


def cargar_pendientes() -> dict:
    p = DATA / "pendientes.json"
    if not p.exists():
        return {}
    return {x["id"]: x for x in json.loads(p.read_text(encoding="utf-8")).get("normas", [])}

# ---------------------------------------------------------------- main
def es_vigente(n: dict) -> bool:
    # "Modificada" = norma en vigor que ha sido modificada por otra posterior
    e = unicodedata.normalize("NFKD", n.get("estado", "")).lower()
    return e.startswith("vigente") or e.startswith("modificada")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sistemas", nargs="+", default=["SF"], choices=list(SISTEMAS))
    ap.add_argument("--solo-catalogo", action="store_true", help="No descarga PDFs")
    ap.add_argument("--incluir-no-vigentes", action="store_true", help="Indexa también el texto de normas no vigentes")
    ap.add_argument("--limite", type=int, default=0, help="Procesar solo N normas (pruebas)")
    ap.add_argument("--recorrer-compendio", action="store_true",
                    help="Vuelve a recorrer todos los temas del Compendio para descubrir normas nuevas "
                         "(más consultas; la SBS puede bloquearlo). Por defecto se usa data/catalogo.json.")
    args = ap.parse_args()

    DATA.mkdir(exist_ok=True)
    catalogo: dict[str, dict] = {}
    archivo_cat = DATA / "catalogo.json"
    if archivo_cat.exists() and not args.recorrer_compendio:
        log("Usando el catálogo existente (data/catalogo.json); no se recorren los temas del Compendio.")
        for n in json.loads(archivo_cat.read_text(encoding="utf-8")):
            n["_ya_indexada"] = bool(n.pop("paginas_indexadas", False))
            if n.get("estado") == "Desconocido":
                n["estado"] = "Vigente"   # el catálogo inicial solo tiene resoluciones vigentes
            catalogo[n["id"]] = n
    else:
        for s in args.sistemas:
            for nid, n in normas_de_sistema(s).items():
                if nid in catalogo:
                    for k in ("temas", "sistemas_compendio"):
                        catalogo[nid][k] = sorted(set(catalogo[nid][k]) | set(n[k]))
                else:
                    catalogo[nid] = n
    ids = list(catalogo)[: args.limite or None]
    log(f"Total normas únicas: {len(catalogo)}")
    if len(catalogo) < 20:
        sys.exit("ERROR: el Compendio devolvió muy pocas normas (¿cambió la web de la SBS?). No se modificó la data.")

    fragmentos = []
    fallidas = 0
    for i, nid in enumerate(ids, 1):
        n = catalogo[nid]
        # Si la norma ya se indexó antes y su texto está en la caché, se reutiliza sin consultar a la SBS
        cache_txt = CACHE / f"{nid}_{re.sub(r'[^\w.]', '', n.get('version', 'v'))}.txt"
        if n.get("_ya_indexada") and cache_txt.exists() and not args.solo_catalogo:
            txt = cache_txt.read_text(encoding="utf-8")
            n["paginas_indexadas"] = bool(txt)
            for j, (et, t) in enumerate(fragmentar(txt)):
                fragmentos.append({"id": f"{nid}-{j}", "n": nid, "s": et, "t": t})
            log(f"[{i}/{len(ids)}] {n['norma']} — ya indexada (caché)")
            continue
        try:
            ficha(n)
        except Exception as e:
            log(f"  ! ficha {nid}: {e}")
            n["_motivo"] = "No se pudo abrir la ficha de la norma en la SBS"
            n["paginas_indexadas"] = False
            fallidas += 1
            if fallidas >= 15 and fallidas > 0.5 * i:
                sys.exit("ERROR: la SBS está rechazando la mayoría de consultas (bloqueo anti-robots). No se modificó la data.")
            continue
        log(f"[{i}/{len(ids)}] {n['norma']} — {n.get('estado')}")
        if args.solo_catalogo or not (args.incluir_no_vigentes or es_vigente(n)):
            continue
        try:
            txt = texto_pdf(n)
        except Exception as e:
            log(f"  ! pdf {nid}: {e}")
            txt = ""
        n["paginas_indexadas"] = bool(txt)
        for j, (et, t) in enumerate(fragmentar(txt)):
            fragmentos.append({"id": f"{nid}-{j}", "n": nid, "s": et, "t": t})

    # Control de calidad: no se reemplaza la data buena por una descarga fallida
    if not args.solo_catalogo:
        candidatas = [n for n in catalogo.values() if "paginas_indexadas" in n]
        con_texto = sum(1 for n in candidatas if n["paginas_indexadas"])
        log(f"Normas con texto extraído: {con_texto}/{len(candidatas)}")
        if candidatas and con_texto < 0.5 * len(candidatas):
            sys.exit("ERROR: menos de la mitad de los PDFs pudo leerse. No se modificó la data.")
        pend = guardar_pendientes(catalogo, args.incluir_no_vigentes, cargar_pendientes())
        log(f"Normas pendientes guardadas en data/pendientes.json: {len(pend)}")
    for n in catalogo.values():
        n.pop("_pdf", None)
        n.pop("_ya_indexada", None)
        n.pop("_motivo", None)

    def clave_fecha(n):
        d = n.get("fecha_emision", "")
        return d[6:10] + d[3:5] + d[0:2]

    lista = sorted(catalogo.values(), key=clave_fecha, reverse=True)
    (DATA / "catalogo.json").write_text(json.dumps(lista, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    archivos = guardar_fragmentos(fragmentos) if not args.solo_catalogo else []
    ahora = ahora_lima()
    meta = {
        "actualizado": ahora.isoformat(timespec="minutes"),
        "fecha_corte": ahora.strftime("%d/%m/%Y"),
        "sistemas": args.sistemas,
        "normas": len(catalogo),
        "normas_con_texto": sum(1 for n in catalogo.values() if n.get("paginas_indexadas")),
        "fragmentos": len(fragmentos) if not args.solo_catalogo else None,
        "archivos_fragmentos": archivos,
        "fuente": URL_COMPENDIO,
    }
    prev = DATA / "meta.json"
    if args.solo_catalogo and prev.exists():
        anterior = json.loads(prev.read_text(encoding="utf-8"))
        meta["fragmentos"] = anterior.get("fragmentos")
        meta["archivos_fragmentos"] = anterior.get("archivos_fragmentos", [])
        meta["normas_con_texto"] = anterior.get("normas_con_texto", 0)
        meta["fecha_texto"] = anterior.get("fecha_texto")  # fecha del último texto completo
    else:
        meta["fecha_texto"] = meta["fecha_corte"]
    prev.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
