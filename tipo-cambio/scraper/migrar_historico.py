"""Uso único: convierte el TC_CasasCambio.csv antiguo al formato de historico.csv.

    python tipo-cambio/scraper/migrar_historico.py ruta/a/TC_CasasCambio.csv
"""

import sys
from pathlib import Path

import pandas as pd

DESTINO = Path(__file__).resolve().parent.parent / "data" / "historico.csv"

df = pd.read_csv(sys.argv[1])
df["t"] = pd.to_datetime(df.Tiempo, format="%d-%m-%y %I:%M %p")
df["Casa"] = df.Casa.replace({"cocos Y Lucas": "Cocos y Lucas"})
df = df[(df.Tc_Compra.between(2, 6)) & (df.Tc_Venta.between(2, 6)) & (df.Tc_Compra <= df.Tc_Venta)]
df = df.sort_values("t")

# Agrupar filas de una misma corrida (separadas por < 5 min) bajo una sola hora
corrida = (df.t.diff() > pd.Timedelta(minutes=5)).cumsum()
df["fecha_hora"] = df.groupby(corrida).t.transform("min").dt.strftime("%Y-%m-%d %H:%M")

out = (df.rename(columns={"Casa": "casa", "Tc_Compra": "compra", "Tc_Venta": "venta"})
       [["fecha_hora", "casa", "compra", "venta"]]
       .drop_duplicates(["fecha_hora", "casa"], keep="last"))

if DESTINO.exists():
    out = pd.concat([out, pd.read_csv(DESTINO)]).drop_duplicates(["fecha_hora", "casa"], keep="last")
out.sort_values(["fecha_hora", "casa"]).to_csv(DESTINO, index=False)
print(f"{len(out)} filas -> {DESTINO}")
