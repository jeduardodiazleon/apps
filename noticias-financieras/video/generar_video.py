"""Genera el video del día de Pulso Financiero.

    python noticias-financieras/video/generar_video.py [AAAA-MM-DD] [carpeta_salida]

Sin fecha usa el último día publicado en data/indice.json.
Necesita: ffmpeg (con rubberband), la fuente Inter, y la muestra de voz en VOZ_REF
(por defecto noticias-financieras/video/voz_ref.wav, que no se guarda en el repo: el flujo
la descifra desde voz_ref.wav.gpg con el secreto VOZ_CLAVE). Opcional: VOZ_ACENTO, otra
muestra de la que se toma solo la pronunciación (acento y entonación); de VOZ_REF se toma
entonces solo el sonido (timbre, sin eco). Se descifra desde voz_acento.wav.gpg.
Salidas: AAAA-MM-DD.mp4, guion.json y descripcion_youtube.txt
"""

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf

AQUI = Path(__file__).resolve().parent
DATA = AQUI.parent / "data"
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(line_buffering=True)

import graficos
import temas  # noqa: E402
import limpieza  # noqa: E402
import guion  # noqa: E402
import musica  # noqa: E402

TONO = 2 ** (-2 / 12)       # 2 semitonos más grave (el tono que eligió el autor)
INTRO_MUSICA = 3.0          # segundos de música sola al inicio
COLA_MUSICA = 3.0           # segundos de música al final
PAUSA = 0.35                # silencio entre frases
VELOCIDAD = float(os.environ.get("VIDEO_VELOCIDAD", "1.2"))  # velocidad de la voz (1.2 = 20% más rápida); con SoX
FPS = 30


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def duracion(p) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", str(p)]))


def preparar_voz(modelo, ref, acento=None):
    """Chatterbox usa los primeros 6 s de la muestra para la pronunciación (parte T3: acento,
    entonación) y los primeros 10 s para el sonido (parte S3Gen: timbre y acústica del cuarto).
    Con `acento`, la pronunciación sale de esa muestra y el sonido de `ref`. Elegido a oído el
    21/12/2026: acento del fragmento "Yape… calle" del 16/12 (menos argentino) + sonido del
    fragmento más seco del 21/12 (sin eco)."""
    from chatterbox.mtl_tts import Conditionals
    if acento:
        modelo.prepare_conditionals(str(acento), exaggeration=0.5)
        t3 = modelo.conds.t3
        modelo.prepare_conditionals(str(ref), exaggeration=0.5)
        modelo.conds = Conditionals(t3, modelo.conds.gen)
        print(f"  Voz mixta: pronunciación de {Path(acento).name}, sonido de {Path(ref).name}")
    else:
        modelo.prepare_conditionals(str(ref), exaggeration=0.5)


def narrar(escenas, ref, carpeta: Path, acento=None):
    import torch
    import torchaudio
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    torch.set_num_threads(os.cpu_count() or 2)
    t0 = time.time()
    modelo = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    print(f"  Modelo de voz cargado ({time.time() - t0:.0f} s)")
    preparar_voz(modelo, ref, acento)
    for e in escenas:
        for i, frase in enumerate(e["frases"]):
            salida = carpeta / f"{e['escena']}_{i}.wav"
            esperado = len(frase) / 15.0  # ~15 caracteres por segundo
            mejor = None
            for intento in range(3):
                torch.manual_seed(7 + intento * 4)
                w = modelo.generate(frase, language_id="es", exaggeration=0.5, cfg_weight=0.5)
                d = w.shape[-1] / modelo.sr
                ok = 0.55 * esperado <= d <= 1.8 * esperado + 1
                if mejor is None or abs(d - esperado) < abs(mejor[1] - esperado):
                    mejor = (w, d)
                if ok:
                    break
                print(f"  ! Frase con duración rara ({d:.1f} s, esperado ~{esperado:.1f} s); repito")
            # Quita el golpe o soplido suelto que el modelo deja a veces tras la última palabra
            limpio, quitado = limpieza.limpiar(mejor[0].squeeze(0).numpy(), modelo.sr)
            torchaudio.save(str(salida), torch.from_numpy(limpio).unsqueeze(0), modelo.sr)
            nota = f", quitado ruido final de {quitado:.2f} s" if quitado else ""
            print(f"  {salida.name}: {len(limpio) / modelo.sr:.1f} s ({time.time() - t0:.0f} s acumulados{nota})")


def montar_escena(e, carpeta: Path, adelanto: float, cola: float) -> Path:
    n = len(e["frases"])
    entradas = []
    for i in range(n):
        entradas += ["-i", carpeta / f"{e['escena']}_{i}.wav"]
    recorte = ("silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
               "silenceremove=start_periods=1:start_threshold=-45dB,areverse")
    f = "".join(f"[{i}:a]{recorte},apad=pad_dur={PAUSA}[a{i}];" for i in range(n))
    f += "".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[o]"
    cruda = carpeta / f"esc_{e['escena']}_cruda.wav"
    ff(*entradas, "-filter_complex", f, "-map", "[o]", "-ar", 24000, "-ac", 1, cruda)
    # Velocidad y tono en un solo paso con SoX ("tempo -s" está pensado para voz). Elegido a oído el
    # 22/12/2026: rubberband (dos pasadas) y loudnorm dinámico añadían un sonido de eco.
    lista = cruda.with_name(cruda.stem + "_sox.wav")
    efectos = ["gain", "-3"]  # margen para que el cambio de tono no recorte picos (el volumen final lo repone)
    if abs(VELOCIDAD - 1) > 1e-3:
        efectos += ["tempo", "-s", f"{VELOCIDAD:.3f}"]
    if abs(TONO - 1) > 1e-3:
        efectos += ["pitch", f"{1200 * math.log2(TONO):.0f}"]
    subprocess.run(["sox", "-V1", str(cruda), str(lista), *efectos], check=True)
    salida = carpeta / f"esc_{e['escena']}.wav"
    ff("-i", lista, "-af", f"adelay={int(adelanto * 1000)}:all=1,apad=pad_dur={cola}", "-ar", 24000, "-ac", 1, salida)
    return salida


def volumen_parejo(entrada: Path, salida: Path, objetivo=-16.0, *extra):
    """Lleva la voz a `objetivo` LUFS con una ganancia fija y un limitador solo para picos.
    No usa loudnorm de una pasada: en modo dinámico comprime y sube las colas, y suena a eco."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(entrada), "-af", "ebur128=framelog=quiet",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    medido = float(r.rsplit("I:", 1)[1].split("LUFS")[0])
    ff("-i", entrada, "-af", f"volume={objetivo - medido:.2f}dB,alimiter=limit=0.89:attack=5:release=50:level=disabled",
       *extra, salida)


def mezclar(voz: Path, total: float, ultima_voz: float, salida: Path):
    """Música: sola al inicio, muy baja bajo la voz y sube al final."""
    m = musica.componer(total + 1)[: int(total * musica.SR)]
    t = np.arange(len(m)) / musica.SR
    pts = [(0, -40), (0.6, 0), (INTRO_MUSICA, 0), (INTRO_MUSICA + 1, -25), (ultima_voz, -25),
           (ultima_voz + 1, -3), (total - 2, -3), (total, -60)]
    db = np.interp(t, [p[0] for p in pts], [p[1] for p in pts])
    m = m * (10 ** (db / 20))[:, None] * 0.55
    mus = salida.with_name("musica.wav"); sf.write(mus, m, musica.SR)
    ff("-i", voz, "-i", mus, "-filter_complex",
       "[0:a][1:a]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.89", "-t", f"{total:.3f}",
       "-ar", 48000, salida)


def tema_del_dia(fecha: str):
    """Edición especial según la fecha (temas.py). VIDEO_TEMA=<clave> la fuerza; 'ninguno' la apaga."""
    return temas.tema_de(fecha, os.environ.get("VIDEO_TEMA", ""))


def clip(png: Path, dur: float, salida: Path, capa=None):
    """Pantalla fija de `dur` segundos; con `capa` (secuencia PNG con transparencia) le superpone una animación."""
    tmp = salida.with_suffix(".tmp.mp4")
    fundidos = f"fade=in:st=0:d=0.3,fade=out:st={dur - 0.3:.3f}:d=0.3"
    if capa:
        ff("-framerate", FPS, "-i", png, "-stream_loop", -1, "-framerate", FPS, "-i", capa, "-filter_complex",
           f"[0:v]loop=-1:1,trim=duration={dur:.3f},setpts=N/{FPS}/TB[b];[1:v]format=rgba[n];"
           f"[b][n]overlay=shortest=1:format=auto,format=yuv420p,{fundidos}",
           "-c:v", "libx264", "-crf", 18, "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", FPS, "-t", f"{dur:.3f}", tmp)
    else:
        ff("-framerate", FPS, "-i", png, "-vf", f"format=yuv420p,loop=-1:1,trim=duration={dur:.3f},{fundidos}",
           "-c:v", "libx264", "-crf", 18, "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", FPS, tmp)
    tmp.rename(salida)


def descripcion(g, dia) -> str:
    noticias = [e["pantalla"] for e in g["escenas"] if "pantalla" in e]
    lineas = [f"Pulso Financiero | {g['fecha_escrita']}", "",
              f"Las {len(noticias)} noticias económicas del Perú de hoy:", ""]
    for p in noticias:
        lineas += [f"▸ {p['titulo']}", f"  Fuente: {p['fuente']} – {p['url']}"]
    lineas += ["", "📰 Todas las noticias: https://tinyurl.com/pulsofinanciero", "",
               "☕ Este canal es gratuito y se mantiene con aportes voluntarios (Yape, Revolut o PayPal, QR al final del video).",
               "", "⚠️ Información referencial; no constituye asesoría financiera. Resúmenes preparados con ayuda de "
               "inteligencia artificial a partir de notas de prensa públicas; la voz del video también es generada con IA.",
               "", "#PulsoFinanciero #Perú #Economía #Finanzas"]
    return "\n".join(lineas)


def main():
    indice = json.loads((DATA / "indice.json").read_text())
    fecha = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else max(d["fecha"] for d in indice["dias"])
    salida_dir = Path(sys.argv[2] if len(sys.argv) > 2 else "salida_video").resolve()
    salida_dir.mkdir(parents=True, exist_ok=True)
    ref = Path(os.environ.get("VOZ_REF", AQUI / "voz_ref.wav"))
    if not ref.exists():
        sys.exit(f"Falta la muestra de voz {ref}")
    acento = os.environ.get("VOZ_ACENTO") or None
    if acento and not Path(acento).exists():
        sys.exit(f"Falta la muestra de acento {acento}")
    dia = json.loads((DATA / "dias" / f"{fecha}.json").read_text())
    print(f"Video de {fecha}: {len(dia['noticias'])} noticias en el día")

    tema = tema_del_dia(fecha)
    graficos.TEMA = tema
    musica.TEMA = tema.get("musica") if tema else None
    if tema:
        print(f"Edición especial: {tema['clave']}")

    print("1/5 Guion")
    g = guion.armar(dia, fecha, tema)
    (salida_dir / "guion.json").write_text(json.dumps(g, ensure_ascii=False, indent=1))
    for e in g["escenas"]:
        print(f"  [{e['escena']}] " + " / ".join(e["frases"]))

    trabajo = Path(tempfile.mkdtemp(prefix="pulso_"))
    print("2/5 Narración (lo más lento)")
    narrar(g["escenas"], ref, trabajo, acento)

    print("3/5 Audio")
    ultimo = len(g["escenas"]) - 1
    piezas, duraciones = [], []
    for i, e in enumerate(g["escenas"]):
        p = montar_escena(e, trabajo, adelanto=0.4 + (INTRO_MUSICA if i == 0 else 0),
                          cola=0.6 + (COLA_MUSICA if i == ultimo else 0))
        piezas.append(p); duraciones.append(duracion(p))
    lista = trabajo / "audio.txt"
    lista.write_text("".join(f"file '{p}'\n" for p in piezas))
    voz = trabajo / "voz.wav"
    unida = trabajo / "voz_unida.wav"
    ff("-f", "concat", "-safe", 0, "-i", lista, "-c", "copy", unida)
    volumen_parejo(unida, voz, -16.0, "-ar", 48000, "-ac", 2)
    total = sum(duraciones)
    mezcla = trabajo / "mezcla.wav"
    mezclar(voz, total, total - COLA_MUSICA - 0.6, mezcla)

    print("4/5 Pantallas")
    fecha_corta = f"{int(fecha[8:])} {guion.MESES[int(fecha[5:7]) - 1][:3]}. {fecha[:4]}"
    clips = []
    capa = graficos.capa(tema, trabajo / "capa") if tema else None
    for e, d in zip(g["escenas"], duraciones):
        png = trabajo / f"{e['escena']}.png"
        if e["escena"] == "intro":
            graficos.intro(png, g["fecha_escrita"], g["temas"])
        elif e["escena"] == "apoyo":
            graficos.apoyo(png, g["fecha_escrita"])
        elif e["escena"] == "cierre":
            graficos.cierre(png, g["fecha_escrita"])
        else:
            graficos.noticia(png, g["fecha_escrita"], e["pantalla"], fecha_corta)
        mp4 = trabajo / f"{e['escena']}.mp4"
        clip(png, d, mp4, None if e["escena"] == "apoyo" else capa)  # sin nieve sobre los QR
        clips.append(mp4)

    print("5/5 Video final")
    lv = trabajo / "video.txt"; lv.write_text("".join(f"file '{c}'\n" for c in clips))
    mudo = trabajo / "mudo.mp4"
    ff("-f", "concat", "-safe", 0, "-i", lv, "-c", "copy", mudo)
    final = salida_dir / f"{fecha}.mp4"
    tmp = final.with_suffix(".tmp.mp4")
    ff("-i", mudo, "-i", mezcla, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
       "-shortest", "-movflags", "+faststart", tmp)
    tmp.rename(final)
    (salida_dir / "descripcion_youtube.txt").write_text(descripcion(g, dia))
    print(f"Listo: {final} ({duracion(final):.1f} s)")
    shutil.rmtree(trabajo, ignore_errors=True)


if __name__ == "__main__":
    main()
