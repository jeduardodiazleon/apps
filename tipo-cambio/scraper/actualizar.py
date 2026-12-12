"""Corre todos los scrapers de tipo de cambio y actualiza los datos de la web.

Pensado para GitHub Actions (cada hora), pero también se puede correr a mano:

    pip install -r tipo-cambio/scraper/requirements.txt
    python tipo-cambio/scraper/actualizar.py

Salidas (en tipo-cambio/data/):
    historico.csv  -> una fila por casa y por corrida (se va acumulando)
    tc.json        -> lo que lee la página (último valor, series y estado)
"""

import json
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

from program.casas_scraper_v1 import CasasScraper              # noqa: E402
from program.cocosylucas_scraper_v5 import CocosyLucasScraper  # noqa: E402
from program.bbvatcambio_scraper_v6 import BBVATCambioScraper  # noqa: E402
from program.helpers import MATRIZ                             # noqa: E402
from program.lectura_texto import DIAGNOSTICOS                 # noqa: E402

LIMA = ZoneInfo("America/Lima")
DATA_DIR = AQUI.parent / "data"
HISTORICO = DATA_DIR / "historico.csv"
JSON_WEB = DATA_DIR / "tc.json"
COLUMNAS = ["fecha_hora", "casa", "compra", "venta"]
DIAS_SERIE_POR_CASA = 180   # historia por casa que se manda a la web
RANGO_VALIDO = (2.0, 6.0)   # filtro de cordura para PEN/USD
MAX_DESVIO_MEDIANA = 0.015  # 1,5 %: máximo desvío del punto medio frente a la mediana de la corrida
MIN_CASAS_MEDIANA = 4       # con menos casas la mediana no es confiable y no se aplica
# Bancos: se muestran en la tabla y el gráfico, pero NO entran en el promedio del mercado
# (su margen es mucho más amplio que el de las casas de cambio online).
FUERA_DEL_PROMEDIO = {"BBVA T-Cambio"}

LINKS = {casa: MATRIZ.loc[casa, "Link"] for casa in MATRIZ.index}
LINKS.update({
    "Cocos y Lucas": "https://www.cocosylucasbcp.com/",
    "BBVA T-Cambio": "https://tcambio.bbva.pe/",
})

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
log = logging.getLogger("FIN120_2630_CasasDeCambio")


def correr_scrapers() -> tuple[pd.DataFrame, list[str]]:
    """Ejecuta los tres scrapers sin escribir los CSV diarios."""
    frames, fallidas = [], []

    casas = CasasScraper()
    try:
        casas.extraer_datos()
        casas.extraer_datos_error()
        casas.procesar_datos()
        frames.append(casas.data)
        fallidas += casas.casas_error
    except Exception as e:  # el resto de scrapers debe seguir
        log.exception(f"CasasScraper falló: {e}")
        fallidas += list(MATRIZ.index)

    for clase in (CocosyLucasScraper, BBVATCambioScraper):
        s = clase()
        try:
            s.extraer_datos()
            if s.error:
                s.extraer_datos()
            s.procesar_datos()
            if s.data.empty:
                fallidas.append(s.nombre)
            frames.append(s.data)
        except Exception as e:
            log.exception(f"{clase.__name__} falló: {e}")
            fallidas.append(s.nombre)

    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=["Casa", "Tc_Compra", "Tc_Venta"]), fallidas
    return pd.concat(frames, ignore_index=True), fallidas


def limpiar(df: pd.DataFrame, ahora: datetime) -> pd.DataFrame:
    out = pd.DataFrame({
        "fecha_hora": ahora.strftime("%Y-%m-%d %H:%M"),
        "casa": df["Casa"],
        "compra": pd.to_numeric(df["Tc_Compra"], errors="coerce"),
        "venta": pd.to_numeric(df["Tc_Venta"], errors="coerce"),
    })
    lo, hi = RANGO_VALIDO
    ok = out.compra.between(lo, hi) & out.venta.between(lo, hi) & (out.compra <= out.venta)
    for _, r in out[~ok].iterrows():
        log.warning(f"Descartado por valores raros: {r.casa} compra={r.compra} venta={r.venta}")
    out = out[ok].drop_duplicates("casa", keep="last")

    # Descarta la casa cuyo punto medio (compra+venta)/2 se aleja demasiado de la mediana
    # de las demás en esta misma corrida (p. ej. una página que mostró otra tarifa).
    # Se usa el punto medio y no compra/venta por separado para no castigar a los bancos,
    # que tienen un margen más amplio pero centrado en el mismo valor.
    if len(out) >= MIN_CASAS_MEDIANA:
        medio = (out.compra + out.venta) / 2
        desvio = (medio / medio.median() - 1).abs()
        raro = desvio > MAX_DESVIO_MEDIANA
        for (_, r), d in zip(out[raro].iterrows(), desvio[raro]):
            log.warning(f"Descartado por alejarse {d:.1%} de la mediana: {r.casa} compra={r.compra} venta={r.venta}")
        out = out[~raro]
    return out


def construir_json(hist: pd.DataFrame, fallidas: list[str], ahora: datetime, nuevas: int) -> dict:
    hist = hist.copy()
    hist["t"] = pd.to_datetime(hist.fecha_hora)
    hist = hist.sort_values("t")

    # Agregado por corrida: mejor compra (la más alta que te pagan por tus $)
    # y mejor venta (la más baja que te cobran por $), más promedios.
    g = hist.groupby("fecha_hora")
    gp = hist[~hist.casa.isin(FUERA_DEL_PROMEDIO)].groupby("fecha_hora")
    agregado = pd.DataFrame({
        "mejor_compra": g.compra.max(),
        "mejor_venta": g.venta.min(),
        # Si en una corrida solo hubo casas excluidas, se usa el promedio de todas
        "prom_compra": gp.compra.mean().reindex(g.compra.mean().index).fillna(g.compra.mean()).round(4),
        "prom_venta": gp.venta.mean().reindex(g.venta.mean().index).fillna(g.venta.mean()).round(4),
        "n": g.casa.count(),
    }).reset_index().sort_values("fecha_hora")

    ultima = hist.fecha_hora.max()
    ult = hist[hist.fecha_hora == ultima]
    # Casas que no salieron en la última corrida: mostrar su último dato si es de < 6 h
    limite = pd.to_datetime(ultima) - timedelta(hours=6)
    previas = (hist[(hist.t >= limite) & (~hist.casa.isin(ult.casa))]
               .drop_duplicates("casa", keep="last"))
    tabla = pd.concat([ult, previas])

    desde = pd.to_datetime(ultima) - timedelta(days=DIAS_SERIE_POR_CASA)
    reciente = hist[hist.t >= desde]
    series = {
        casa: [[r.fecha_hora, r.compra, r.venta] for r in d.itertuples()]
        for casa, d in reciente.groupby("casa")
    }

    return {
        "generado": ahora.strftime("%Y-%m-%d %H:%M"),
        "zona_horaria": "America/Lima",
        "ultima_corrida": ultima,
        "casas_ok_ultima_corrida": nuevas,
        "casas_fallidas": sorted(set(fallidas)),
        "actual": [
            {"casa": r.casa, "compra": r.compra, "venta": r.venta,
             "spread": round(r.venta - r.compra, 4), "fecha_hora": r.fecha_hora,
             "link": LINKS.get(r.casa, "")}
            for r in tabla.itertuples()
        ],
        "agregado": agregado[["fecha_hora", "mejor_compra", "mejor_venta",
                              "prom_compra", "prom_venta", "n"]].values.tolist(),
        "series": series,
        "fuera_del_promedio": sorted(FUERA_DEL_PROMEDIO),
    }


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ahora = datetime.now(LIMA)

    crudo, fallidas = correr_scrapers()
    nuevo = limpiar(crudo, ahora) if not crudo.empty else pd.DataFrame(columns=COLUMNAS)
    log.info(f"Casas OK: {len(nuevo)} | Fallidas: {sorted(set(fallidas))}")

    hist = pd.read_csv(HISTORICO) if HISTORICO.exists() else pd.DataFrame(columns=COLUMNAS)
    if not nuevo.empty:
        hist = pd.concat([hist, nuevo], ignore_index=True)
        hist.to_csv(HISTORICO, index=False)

    if hist.empty:
        log.error("No hay datos para publicar.")
        return
    datos = construir_json(hist, fallidas, ahora, len(nuevo))
    # Qué se vio en las páginas que fallaron (para poder corregirlas sin revisar los logs)
    (DATA_DIR / "diagnostico.json").write_text(json.dumps(
        {"fecha_hora": ahora.strftime("%Y-%m-%d %H:%M"), "fallidas": sorted(set(fallidas)), "detalle": DIAGNOSTICOS},
        ensure_ascii=False, indent=1), encoding="utf-8")
    JSON_WEB.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log.info(f"Actualizado {JSON_WEB} ({len(hist)} filas en el histórico)")


if __name__ == "__main__":
    main()
