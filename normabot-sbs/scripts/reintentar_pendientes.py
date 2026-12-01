#!/usr/bin/env python3
"""
Reintenta SOLO las normas que quedaron sin texto (las de data/pendientes.json),
añade al bot las que logre cargar y reescribe data/pendientes.json con las que sigan faltando.

Se puede ejecutar tantas veces como haga falta: cada vez trabaja únicamente con lo pendiente.

Uso:
  python scripts/reintentar_pendientes.py            # reintenta las pendientes "reintentables"
  python scripts/reintentar_pendientes.py --todas    # incluye también escaneadas / sin PDF
  python scripts/reintentar_pendientes.py --ids 1097 976   # solo esas normas (normaId de la SBS)

Si data/pendientes.json aún no existe, se arma a partir del catálogo
(todas las normas vigentes que todavía no tienen texto).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualizar_normativa as base  # noqa: E402  (reutiliza descarga, lectura y fragmentación)

log = base.log
DATA = base.DATA


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--todas", action="store_true", help="Reintentar también las marcadas como no reintentables")
    ap.add_argument("--ids", nargs="+", help="Reintentar solo estos normaId")
    args = ap.parse_args()

    archivo_cat = DATA / "catalogo.json"
    catalogo = {n["id"]: n for n in json.loads(archivo_cat.read_text(encoding="utf-8"))}
    for n in catalogo.values():
        if n.get("estado") == "Desconocido":
            n["estado"] = "Vigente"

    pendientes = base.cargar_pendientes()
    if not pendientes:
        log("No existe data/pendientes.json: se arma con las normas vigentes que aún no tienen texto.")
        pendientes = {n["id"]: {"id": n["id"], "motivo": "Sin texto cargado", "reintentable": True, "intentos": 0}
                      for n in catalogo.values() if not n.get("paginas_indexadas") and base.es_vigente(n)}

    if args.ids:
        objetivo = [i for i in args.ids if i in catalogo]
    else:
        objetivo = [i for i, p in pendientes.items() if i in catalogo and (args.todas or p.get("reintentable", True))]

    log(f"Pendientes: {len(pendientes)} · a reintentar ahora: {len(objetivo)}")
    if not objetivo:
        log("No hay normas que reintentar.")
        return

    fragmentos = base.cargar_fragmentos()
    logradas, intentados = [], set()
    for k, nid in enumerate(objetivo, 1):
        n = catalogo[nid]
        intentados.add(nid)
        log(f"[{k}/{len(objetivo)}] {n.get('norma', nid)}")
        try:
            base.ficha(n)
        except Exception as e:
            log(f"  ! ficha: {e}")
            n["_motivo"] = "No se pudo abrir la ficha de la norma en la SBS"
            n["paginas_indexadas"] = False
            continue
        try:
            txt = base.texto_pdf(n)
        except Exception as e:
            log(f"  ! pdf: {e}")
            txt = ""
        if not txt:
            n["paginas_indexadas"] = False
            continue
        nuevos = [{"id": f"{nid}-{j}", "n": nid, "s": et, "t": t} for j, (et, t) in enumerate(base.fragmentar(txt))]
        if not nuevos:
            n["paginas_indexadas"] = False
            n["_motivo"] = "El PDF no tiene texto suficiente"
            continue
        fragmentos = [f for f in fragmentos if f["n"] != nid] + nuevos
        n["paginas_indexadas"] = True
        logradas.append(n.get("norma", nid))
        log(f"  ✓ cargada ({len(nuevos)} fragmentos)")

    # Guardar resultados (solo se añaden normas; nada de lo ya cargado se pierde)
    restantes = base.guardar_pendientes(catalogo, anteriores=pendientes, intentados=intentados)
    for n in catalogo.values():
        n.pop("_pdf", None)
        n.pop("_motivo", None)
    if logradas:
        archivos = base.guardar_fragmentos(fragmentos)
        lista = sorted(catalogo.values(), key=lambda n: (n.get("fecha_emision", "")[6:10] + n.get("fecha_emision", "")[3:5]
                                                         + n.get("fecha_emision", "")[0:2]), reverse=True)
        archivo_cat.write_text(json.dumps(lista, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        meta_p = DATA / "meta.json"
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}
        meta.update({
            "normas_con_texto": sum(1 for n in catalogo.values() if n.get("paginas_indexadas")),
            "fragmentos": len(fragmentos),
            "archivos_fragmentos": archivos,
            "ultimo_reintento": base.ahora_lima().strftime("%d/%m/%Y %H:%M"),
        })
        meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    log("")
    log(f"Cargadas en este intento: {len(logradas)}")
    for x in logradas:
        log(f"  ✓ {x}")
    log(f"Siguen pendientes: {len(restantes)} (reintentables: {sum(1 for x in restantes if x['reintentable'])})")
    for x in restantes:
        log(f"  · {x['norma']} — {x['motivo']}")

    # Resumen visible en la página de la ejecución de GitHub Actions
    try:
        import os
        ruta = os.environ.get("GITHUB_STEP_SUMMARY")
        if ruta:
            with open(ruta, "a", encoding="utf-8") as f:
                f.write(f"### Reintento de normas pendientes\n\n- Cargadas ahora: **{len(logradas)}**\n"
                        f"- Siguen pendientes: **{len(restantes)}**\n\n")
                if logradas:
                    f.write("**Cargadas:**\n" + "".join(f"- {x}\n" for x in logradas) + "\n")
                if restantes:
                    f.write("**Pendientes:**\n" + "".join(f"- {x['norma']} — {x['motivo']}\n" for x in restantes))
    except Exception:
        pass


if __name__ == "__main__":
    main()
