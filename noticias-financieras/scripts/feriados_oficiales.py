"""Consulta el calendario oficial de feriados y días no laborables del Perú y lo guarda para el video.

    python feriados_oficiales.py [AÑO]      (sin año: el próximo si es diciembre, si no el actual)

Fuentes:
  1) La librería `holidays` (se actualiza en cada revisión): feriados nacionales del Perú, incluidos los nuevos por ley.
  2) Gemini con búsqueda en Google (El Peruano, gob.pe), opcional: días no laborables y fechas que la librería aún no
     tenga. Se le pregunta DOS veces y solo se aceptan las fechas que salen en ambas. Si la cuota de búsqueda no
     alcanza, se sigue solo con la librería.
Guarda data/feriados/AÑO.json y escribe en informe_feriados.md las diferencias con el calendario de
video/temas.py (fechas nuevas → se usan solas con el tema genérico de feriado; fechas que faltan → aviso).
"""
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import requests

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "video"))
import temas  # noqa: E402

sys.path.insert(0, str(AQUI))
from actualizar_noticias import modelos_disponibles  # noqa: E402

DESTINO = AQUI.parent / "data" / "feriados"
PROMPT = """Busca en fuentes oficiales del Perú (diario oficial El Peruano, gob.pe, Ministerio de Trabajo, PCM)
el calendario de {anio}:
1) todos los FERIADOS NACIONALES de {anio} (los del Decreto Legislativo 713 y sus modificatorias, y cualquier
   feriado nuevo creado por ley), con la fecha en que se celebran;
2) los DÍAS NO LABORABLES de {anio} ya declarados por decreto supremo (si todavía no hay ninguno, no inventes).
Si una norma publicada traslada un feriado a otro día, pon la fecha trasladada.
Responde SOLO con JSON válido, sin texto adicional, con esta forma:
{{"feriados": [{{"fecha": "AAAA-MM-DD", "nombre": "nombre corto", "tipo": "feriado" | "no_laborable",
"fuente": "URL"}}]}}"""


def preguntar(modelo: str, clave: str, anio: int) -> list[dict]:
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
        headers={"x-goog-api-key": clave, "Content-Type": "application/json"},
        json={"contents": [{"role": "user", "parts": [{"text": PROMPT.format(anio=anio)}]}],
              "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0}},
        timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    partes = r.json()["candidates"][0]["content"]["parts"]
    t = "".join(p.get("text", "") for p in partes if not p.get("thought"))
    t = t[t.find("{"): t.rfind("}") + 1]
    lista = json.loads(t)["feriados"]
    limpia = []
    for x in lista:
        try:
            d = date.fromisoformat(str(x["fecha"])[:10])
        except Exception:
            continue
        if d.year != anio:
            continue
        tipo = "no_laborable" if "no" in str(x.get("tipo", "")).lower() else "feriado"
        limpia.append({"fecha": d.isoformat(), "nombre": str(x.get("nombre", "")).strip()[:60] or "Feriado",
                       "tipo": tipo, "fuente": str(x.get("fuente", ""))[:300]})
    return limpia


def main():
    hoy = date.today()
    anio = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else (hoy.year + 1 if hoy.month == 12 else hoy.year)
    import holidays
    base = {}
    for d, nombre in sorted(holidays.country_holidays("PE", years=anio, language="es").items()):
        if d.weekday() == 6 and "Resurrección" in nombre:
            continue  # Domingo de Resurrección: domingo, no es feriado aparte
        base[d.isoformat()] = {"fecha": d.isoformat(), "nombre": nombre, "tipo": "feriado", "fuente": f"holidays {holidays.__version__}"}
    print(f"  Librería holidays {holidays.__version__}: {len(base)} feriados")
    fijos = {f"{anio}-01-01", f"{anio}-07-28", f"{anio}-07-29", f"{anio}-12-25"}
    if not fijos <= set(base):
        sys.exit(f"La librería no trae los feriados fijos {sorted(fijos - set(base))}; no cambio nada.")

    # Gemini con búsqueda (opcional): dos respuestas que coincidan
    respuestas, nota_ia = [], ""
    clave = os.environ.get("GEMINI_API_KEY")
    if clave:
        for modelo in modelos_disponibles(clave):
            if len(respuestas) == 2:
                break
            try:
                lista = preguntar(modelo, clave, anio)
                if lista:
                    respuestas.append(lista)
                    print(f"  {modelo}: {len(lista)} fechas")
            except Exception as e:
                print(f"  {modelo} falló: {type(e).__name__}: {str(e)[:400]}")
    if len(respuestas) < 2:
        nota_ia = ("No se pudo consultar a Gemini con búsqueda (cuota o error): esta revisión no incluye días "
                   "no laborables decretados; se reintenta el día 1 de cada mes.")
        print("  " + nota_ia)
        a = b = {}
    else:
        a = {x["fecha"]: x for x in respuestas[0]}; b = {x["fecha"]: x for x in respuestas[1]}
    extra = {f: {**a[f], "tipo": "no_laborable" if a[f]["tipo"] == b[f]["tipo"] == "no_laborable" else "feriado"}
             for f in set(a) & set(b) if f not in base}
    dudosas = sorted((set(a) ^ set(b)) - set(base))
    oficial = sorted(list(base.values()) + list(extra.values()), key=lambda x: x["fecha"])

    # Comparación con el calendario del video (temas.py): qué fechas oficiales no tiene y cuáles sobran
    propias = temas.fechas_del_anio(anio)
    feriados_propios = {d.isoformat() for d, k in propias.items()
                        if k in ("feriado", "semana_santa", "anio_nuevo", "trabajo", "bandera", "fiestas_patrias",
                                 "santa_rosa", "navidad")}
    feriados_propios.discard(f"{anio}-12-24")  # Nochebuena no es feriado
    nuevas = [x for x in oficial if date.fromisoformat(x["fecha"]) not in propias]
    faltan = sorted(feriados_propios - {x["fecha"] for x in oficial if x["tipo"] == "feriado"})

    DESTINO.mkdir(parents=True, exist_ok=True)
    archivo = DESTINO / f"{anio}.json"
    anterior = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}
    datos = {"anio": anio, "revisado": hoy.isoformat(), "feriados": oficial, "dudosas": dudosas}
    cambio = [x["fecha"] + x["tipo"] for x in anterior.get("feriados", [])] != [x["fecha"] + x["tipo"] for x in oficial]
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    l = [f"## Feriados {anio} del Perú (revisado el {hoy.isoformat()})", "",
         f"Calendario: **{len(oficial)} fechas** ({len(base)} feriados nacionales + {len(extra)} confirmadas por Gemini).", ""]
    if nota_ia:
        l += [f"> {nota_ia}", ""]
    l += [f"- {x['fecha']} · {x['nombre']}{' (día no laborable)' if x['tipo'] == 'no_laborable' else ''}" for x in oficial]
    if nuevas:
        l += ["", "### Fechas nuevas que el video no tenía", "Se usarán solas con el tema genérico de feriado:", ""]
        l += [f"- {x['fecha']} · {x['nombre']} ({x['tipo'].replace('_', ' ')}) {x['fuente']}" for x in nuevas]
    if faltan:
        l += ["", "### Feriados del video que no aparecen en el calendario oficial",
              "Revisa si se eliminaron o se trasladaron (el video los seguirá mostrando hasta que se ajuste temas.py):", ""]
        l += [f"- {f}" for f in faltan]
    if dudosas:
        l += ["", "### Fechas que solo salieron en una de las dos consultas (no se usan)", ""] + [f"- {f}" for f in dudosas]
    informe = "\n".join(l) + "\n"
    Path("informe_feriados.md").write_text(informe, encoding="utf-8")
    print(informe)
    # Para el workflow: avisar solo si hay algo que revisar o el calendario cambió
    hay_aviso = bool(nuevas or faltan) and cambio
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
        f.write(f"aviso={'si' if hay_aviso else 'no'}\nanio={anio}\n")


if __name__ == "__main__":
    main()
