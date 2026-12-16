"""Muestras de prueba de la voz (siglas y acento) para elegir ajustes a oído.

    python noticias-financieras/video/prueba_voz.py carpeta_salida

Usa la misma muestra de voz (VOZ_REF) y el mismo procesado que el video
(2 semitonos más grave, velocidad VIDEO_VELOCIDAD, -16 LUFS). Deja un MP3 por muestra.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import torch
import torchaudio
from chatterbox.mtl_tts import ChatterboxMultilingualTTS

sys.stdout.reconfigure(line_buffering=True)
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from generar_video import TONO, VELOCIDAD  # noqa: E402

REF = os.environ.get("VOZ_REF", str(AQUI / "voz_ref.wav"))
SALIDA = Path(sys.argv[1] if len(sys.argv) > 1 else "prueba_voz")
SALIDA.mkdir(parents=True, exist_ok=True)

# Frase con "ll" e "y" (donde más se nota el acento rioplatense) y entonación de noticiero
ACENTO = ("Ayer el dólar llegó a tres soles con cuarenta y cinco céntimos, y ya muchos analistas "
          "creen que en las próximas semanas seguirá subiendo.")

#            nombre                    exaggeration cfg_weight temperature
AJUSTES = [("A_actual",                0.50,        0.50,      0.80),
           ("B_menos_guia",            0.40,        0.30,      0.80),
           ("C_mas_guia",              0.40,        0.80,      0.80),
           ("D_mas_estable",           0.40,        0.50,      0.60),
           ("E_neutro",                0.25,        0.50,      0.70)]

SIGLAS = [("1_actual_con_comas",  "La ce, te, ese, la ese, be, ese y la ese, eme, uve publicaron nuevas reglas."),
          ("2_sin_comas",         "La ce te ese, la ese be ese y la ese eme uve publicaron nuevas reglas."),
          ("3_palabra_junta",     "La cetéese, la esebéese y la esemeúve publicaron nuevas reglas."),
          ("4_siglas_tal_cual",   "La CTS, la SBS y la SMV publicaron nuevas reglas.")]


def guardar(w, sr, nombre):
    crudo = SALIDA / f"{nombre}.wav"
    torchaudio.save(str(crudo), w, sr)
    args = ["ffmpeg", "-v", "error", "-y", "-i", crudo, "-af",
            f"rubberband=pitch={TONO:.4f}:formant=preserved,"
            f"rubberband=tempo={VELOCIDAD:.3f}:pitchq=quality,loudnorm=I=-16:TP=-1.5",
            "-ar", 44100, "-ac", 1, "-b:a", "128k", SALIDA / f"{nombre}.mp3"]
    subprocess.run(list(map(str, args)), check=True)
    crudo.unlink()


def main():
    torch.set_num_threads(os.cpu_count() or 2)
    t0 = time.time()
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    for nombre, ex, cfg, temp in AJUSTES:
        torch.manual_seed(7)
        w = m.generate(ACENTO, language_id="es", audio_prompt_path=REF,
                       exaggeration=ex, cfg_weight=cfg, temperature=temp)
        guardar(w, m.sr, f"acento_{nombre}")
        print(f"acento_{nombre} listo ({time.time() - t0:.0f} s)")
    for nombre, texto in SIGLAS:
        torch.manual_seed(7)
        w = m.generate(texto, language_id="es", audio_prompt_path=REF, exaggeration=0.5, cfg_weight=0.5)
        guardar(w, m.sr, f"siglas_{nombre}")
        print(f"siglas_{nombre} listo ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
