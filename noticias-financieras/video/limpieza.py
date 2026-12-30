"""Quita ruidos sueltos que el modelo de voz deja a veces al final (o al inicio) de una frase:
un soplido o chasquido corto, separado de la voz por una pausa. Pasaba sobre todo después de "¡Hasta pronto!"."""
import numpy as np

VENTANA = 0.02        # s
UMBRAL_DB = -40.0     # dB por debajo del pico de la frase = silencio
PAUSA_MIN = 0.18      # s de silencio que separa el ruido de la voz
RUIDO_MAX = 0.55      # s: un tramo final más corto que esto, tras una pausa, se considera ruido


def tramos(x: np.ndarray, sr: int):
    """Tramos con sonido: lista de (inicio, fin) en muestras."""
    h = max(1, int(sr * VENTANA))
    n = len(x) // h
    if n == 0:
        return []
    e = np.sqrt(np.mean(x[: n * h].reshape(n, h) ** 2, axis=1)) + 1e-9
    db = 20 * np.log10(e / e.max())
    activo = db > UMBRAL_DB
    out, ini = [], None
    for i, a in enumerate(activo):
        if a and ini is None:
            ini = i
        elif not a and ini is not None:
            out.append([ini * h, i * h]); ini = None
    if ini is not None:
        out.append([ini * h, n * h])
    # une tramos separados por pausas muy cortas (sílabas de la misma palabra)
    unidos = []
    for t in out:
        if unidos and (t[0] - unidos[-1][1]) < PAUSA_MIN * sr:
            unidos[-1][1] = t[1]
        else:
            unidos.append(t)
    return unidos


def limpiar(x: np.ndarray, sr: int) -> tuple[np.ndarray, float]:
    """Devuelve el audio sin ruidos sueltos en los extremos y los segundos quitados."""
    x = np.asarray(x, dtype=np.float32)
    t = tramos(x, sr)
    quitado = 0.0
    # al final (lo habitual) y, por si acaso, al inicio; nunca deja la frase vacía
    while len(t) > 1 and (t[-1][1] - t[-1][0]) < RUIDO_MAX * sr:
        quitado += (len(x) - t[-1][0]) / sr
        x = x[: t[-2][1] + int(0.08 * sr)]
        t = t[:-1]
    while len(t) > 1 and (t[0][1] - t[0][0]) < 0.25 * sr:
        corte = max(0, t[1][0] - int(0.05 * sr))
        quitado += corte / sr
        x = x[corte:]
        t = [[a - corte, b - corte] for a, b in t[1:]]
    if quitado:  # pequeño fundido para que el corte no suene
        f = min(len(x), int(0.03 * sr))
        x[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    return x, quitado
