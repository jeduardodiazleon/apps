"""Dibuja las pantallas del video (vertical 1080x1920) con cairo."""

import io
import math
from pathlib import Path

import cairocffi as cairo
from PIL import Image

W, H = 1080, 1920
NAVY = (0.05, 0.09, 0.18); NAVY2 = (0.09, 0.15, 0.28); GOLD = (0.98, 0.74, 0.18)
WHITE = (1, 1, 1); MUTED = (0.70, 0.76, 0.86); RED = (0.95, 0.36, 0.33)
F = "Inter"
TEMA = None  # None o "navidad": lo fija generar_video según la fecha (o VIDEO_TEMA)
VERDE = (0.18, 0.72, 0.42); ROJO = (0.93, 0.25, 0.28); NIEVE = (0.96, 0.97, 1.0)
RAIZ = Path(__file__).resolve().parents[2]
QR = {"Yape": RAIZ / "assets" / "apoyo" / "qr-yape.jpg", "Revolut": RAIZ / "assets" / "apoyo" / "qr-revolut.jpg",
      "PayPal": RAIZ / "assets" / "apoyo" / "qr-paypal.png"}
CATEGORIAS = {
    "credito": "Crédito", "microfinanzas": "Microfinanzas", "calidad": "Calidad de cartera",
    "solvencia": "Solvencia", "rentabilidad": "Rentabilidad", "fondeo": "Depósitos",
    "regulacion": "Regulación", "innovacion": "Innovación", "pagos": "Pagos",
    "inclusion": "Inclusión financiera", "mercado": "Mercado de capitales", "politica_monetaria": "Política monetaria",
    "pensiones_seguros": "Pensiones y seguros", "internacional": "Internacional",
}


def _font(c, size, bold):
    c.select_font_face(F, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(size)


def ancho(c, t, size, bold=False):
    _font(c, size, bold); return c.text_extents(t)[4]


def txt(c, t, x, y, size, col, bold=False, anchor="l", maxw=None):
    """Escribe una línea; si no cabe en maxw, reduce el tamaño."""
    if maxw:
        while size > 20 and ancho(c, t, size, bold) > maxw:
            size -= 4
    _font(c, size, bold); e = c.text_extents(t)
    if anchor == "c":
        x = x - e[2] / 2 - e[0]
    c.set_source_rgb(*col); c.move_to(x, y); c.show_text(t)
    return size


def lineas(c, t, size, maxw, bold):
    _font(c, size, bold); out, line = [], ""
    for w in t.split():
        test = (line + " " + w).strip()
        if c.text_extents(test)[4] > maxw and line:
            out.append(line); line = w
        else:
            line = test
    if line: out.append(line)
    return out


def bloque(c, t, x, y, size, col, maxw, max_lineas, bold=False, lh=1.25):
    """Texto en varias líneas; achica la letra hasta que entre en max_lineas."""
    while size > 22 and len(lineas(c, t, size, maxw, bold)) > max_lineas:
        size -= 3
    ls = lineas(c, t, size, maxw, bold)[:max_lineas]
    for l in ls:
        txt(c, l, x, y, size, col, bold); y += size * lh
    return y


def rr(c, x, y, w, h, r):
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()


def base(fecha_escrita):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); c = cairo.Context(s)
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, *NAVY2); g.add_color_stop_rgb(1, *NAVY)
    c.set_source(g); c.paint()
    c.set_source_rgba(*GOLD, 0.18); c.set_line_width(6)
    pts = [(0, 1700), (300, 1700), (360, 1600), (430, 1800), (500, 1650), (560, 1700), (1080, 1700)]
    c.move_to(*pts[0]); [c.line_to(*p) for p in pts[1:]]; c.stroke()
    if TEMA == "navidad":
        _navidad_fondo(c)
    c.set_source_rgb(*GOLD); c.rectangle(80, 110, 14, 60); c.fill()
    txt(c, "PULSO FINANCIERO", 112, 160, 40, WHITE, bold=True)
    txt(c, fecha_escrita, 80, 230, 32, MUTED)
    if TEMA == "navidad":
        _navidad_marco(c)
    return s, c


# ---------- edición navideña ----------
def _navidad_fondo(c):
    """Copos quietos muy suaves en el fondo (la nieve que cae va aparte, como capa animada)."""
    import random
    r = random.Random(25)
    for _ in range(140):
        x, y, rad = r.uniform(0, W), r.uniform(0, H), r.uniform(1.5, 4)
        c.set_source_rgba(*NIEVE, r.uniform(0.05, 0.16)); c.arc(x, y, rad, 0, 2 * math.pi); c.fill()


def arbol(c, x, y, h):
    """Arbolito: tres triángulos, tronco y estrella. (x, y) = base centrada."""
    c.set_source_rgb(0.45, 0.28, 0.16); c.rectangle(x - h * 0.06, y - h * 0.12, h * 0.12, h * 0.12); c.fill()
    for k, (yb, ancho_) in enumerate([(0.12, 0.62), (0.38, 0.5), (0.6, 0.36)]):
        c.set_source_rgb(*(VERDE if k % 2 == 0 else (0.13, 0.6, 0.35)))
        c.move_to(x - h * ancho_ / 2, y - h * yb); c.line_to(x + h * ancho_ / 2, y - h * yb)
        c.line_to(x, y - h * (yb + 0.34)); c.close_path(); c.fill()
    for (dx, dy, col) in [(-0.12, 0.25, ROJO), (0.1, 0.33, GOLD), (-0.05, 0.5, NIEVE), (0.07, 0.64, ROJO)]:
        c.set_source_rgb(*col); c.arc(x + dx * h, y - dy * h, h * 0.035, 0, 2 * math.pi); c.fill()
    _estrella(c, x, y - h * 0.97, h * 0.09, GOLD)


def _estrella(c, x, y, r, col):
    c.new_path()
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr_ = r if i % 2 == 0 else r * 0.45
        c.line_to(x + rr_ * math.cos(a), y + rr_ * math.sin(a))
    c.close_path(); c.set_source_rgb(*col); c.fill()


def _navidad_marco(c):
    # Guirnalda de luces colgando arriba
    c.set_source_rgba(0.12, 0.35, 0.2, 1); c.set_line_width(5)
    tramos = 4; ancho_t = W / tramos
    pts = []
    for k in range(tramos):
        x0 = k * ancho_t
        for i in range(0, 13):
            t = i / 12; xx = x0 + t * ancho_t; yy = 26 + 46 * math.sin(math.pi * t)
            pts.append((xx, yy))
    c.move_to(*pts[0]); [c.line_to(*p) for p in pts[1:]]; c.stroke()
    colores = [ROJO, GOLD, VERDE, (0.35, 0.65, 1.0)]
    for j, (xx, yy) in enumerate(pts[3::4]):
        col = colores[j % 4]
        g = cairo.RadialGradient(xx, yy + 14, 2, xx, yy + 14, 34)
        g.add_color_stop_rgba(0, *col, 0.55); g.add_color_stop_rgba(1, *col, 0)
        c.set_source(g); c.arc(xx, yy + 14, 34, 0, 2 * math.pi); c.fill()
        c.set_source_rgb(*col); c.save(); c.translate(xx, yy + 14); c.scale(1, 1.35)
        c.arc(0, 0, 10, 0, 2 * math.pi); c.restore(); c.fill()
    # Etiqueta "Edición navideña" con arbolito, arriba a la derecha
    arbol(c, 950, 215, 125)
    txt(c, "Edición", 815, 158, 30, GOLD, bold=True, anchor="c")
    txt(c, "navideña", 815, 194, 30, GOLD, bold=True, anchor="c")
    # Nieve acumulada abajo
    c.set_source_rgb(*NIEVE)
    c.move_to(0, H)
    for i in range(0, 121):
        x = i * W / 120
        c.line_to(x, H - 36 - 12 * math.sin(x / 95) - 8 * math.sin(x / 41 + 1.3))
    c.line_to(W, H); c.close_path(); c.fill()


def pill(c, t, x, y, col):
    w = ancho(c, t, 30, True) + 56
    if x + w > W - 80: return x
    c.set_source_rgb(*col); rr(c, x, y, w, 64, 32); c.fill()
    txt(c, t, x + 28, y + 44, 30, NAVY, bold=True); return x + w + 20


def card(c, y, h):
    c.set_source_rgba(1, 1, 1, 0.06); rr(c, 80, y, 920, h, 36); c.fill()


def intro(ruta, fecha_escrita, temas):
    s, c = base(fecha_escrita)
    if TEMA == "navidad":
        txt(c, "¡Feliz Navidad!", 80, 610, 84, ROJO, bold=True)
    txt(c, "Resumen", 80, 760, 110, WHITE, bold=True)
    txt(c, "financiero", 80, 890, 110, GOLD, bold=True)
    txt(c, "del Perú", 80, 1020, 110, WHITE, bold=True)
    # Lista de temas: una línea por noticia; si son muchas, se achica y se resume el resto
    MAX_LISTA = 7
    mostrar = temas if len(temas) <= MAX_LISTA else temas[:MAX_LISTA - 1] + [f"y {len(temas) - MAX_LISTA + 1} noticias más"]
    paso = 90 if len(mostrar) <= 4 else 72
    size = 48 if len(mostrar) <= 4 else 42
    for i, t in enumerate(mostrar):
        y = 1140 + i * paso
        c.set_source_rgb(*GOLD); c.arc(110, y - size * 0.3, 11, 0, 2 * math.pi); c.fill()
        txt(c, t, 145, y, size, WHITE, maxw=840)
    s.write_to_png(str(ruta))


def noticia(ruta, fecha_escrita, p, fecha_corta):
    s, c = base(fecha_escrita)
    x = 80
    etiquetas = [CATEGORIAS.get(k, k).upper() for k in p.get("categorias", [])][:2] or [p.get("entidad", "").upper()]
    for i, t in enumerate(etiquetas):
        if t: x = pill(c, t, x, 330, GOLD if i == 0 else MUTED)
    if len(lineas(c, p["titulo"], 66, 920, True)) <= 2:
        bloque(c, p["titulo"], 80, 520, 66, WHITE, 920, 2, bold=True)
    else:
        bloque(c, p["titulo"], 80, 470, 56, WHITE, 920, 3, bold=True, lh=1.22)
    card(c, 700, 420)
    txt(c, p.get("cifra", ""), 540, 960, 210, GOLD, bold=True, anchor="c", maxw=840)
    txt(c, p.get("cifra_etiqueta", ""), 540, 1075, 40, MUTED, anchor="c", maxw=840)
    if p.get("dato"):
        maxl = 3 if p.get("dato_titulo") else 4
        n = min(maxl, len(lineas(c, p["dato"], 50, 820, True)))
        alto = 60 + (75 if p.get("dato_titulo") else 0) + n * 62 + 30
        card(c, 1160, alto)
        y = 1240
        if p.get("dato_titulo"):
            txt(c, p["dato_titulo"], 130, y, 38, MUTED, maxw=820); y += 75
        bloque(c, p["dato"], 130, y, 50, WHITE, 820, maxl, bold=True)
    if p.get("fuente"):
        txt(c, f"Fuente: {p['fuente']} · {fecha_corta}", 80, 1820, 30, MUTED, maxw=920)
    s.write_to_png(str(ruta))


def _qr(c, nombre, x, y, size, etiqueta=48, sep=90):
    c.set_source_rgb(1, 1, 1); rr(c, x - 20, y - 20, size + 40, size + 40, 28); c.fill()
    im = Image.open(QR[nombre]).convert("RGB"); b = io.BytesIO(); im.save(b, "PNG"); b.seek(0)
    q = cairo.ImageSurface.create_from_png(b); k = size / max(q.get_width(), q.get_height())
    c.save(); c.translate(x + (size - q.get_width() * k) / 2, y + (size - q.get_height() * k) / 2)
    c.scale(k, k); c.set_source_surface(q, 0, 0); c.get_source().set_filter(cairo.FILTER_GOOD); c.paint(); c.restore()
    txt(c, nombre, x + size / 2, y + size + sep, etiqueta, WHITE, bold=True, anchor="c")


def apoyo(ruta, fecha_escrita):
    s, c = base(fecha_escrita)
    txt(c, "¿Te sirve este boletín?", 540, 400, 64, WHITE, bold=True, anchor="c")
    bloque(c, "Es gratuito y se mantiene con aportes voluntarios.", 150, 480, 40, MUTED, 800, 2)
    # Yape y Revolut arriba, PayPal centrado abajo (QR de 360 px: se pueden escanear desde otra pantalla)
    _qr(c, "Yape", 110, 640, 360, etiqueta=44, sep=78)
    _qr(c, "Revolut", 610, 640, 360, etiqueta=44, sep=78)
    _qr(c, "PayPal", 360, 1160, 360, etiqueta=44, sep=78)
    s.write_to_png(str(ruta))


def cierre(ruta, fecha_escrita):
    s, c = base(fecha_escrita)
    if TEMA == "navidad":
        arbol(c, 540, 620, 300)
        txt(c, "¡Feliz Navidad!", 540, 760, 96, ROJO, bold=True, anchor="c")
        txt(c, "y un próspero año nuevo", 540, 850, 50, WHITE, anchor="c")
    else:
        txt(c, "¡Hasta pronto!", 540, 850, 96, WHITE, bold=True, anchor="c")
    c.set_source_rgb(*GOLD); rr(c, 290, 960, 500, 110, 55); c.fill()
    txt(c, "Suscríbete", 540, 1035, 52, NAVY, bold=True, anchor="c")
    bloque(c, "Información referencial; no constituye asesoría financiera. Consulta siempre la nota original.",
           130, 1250, 34, MUTED, 820, 3)
    s.write_to_png(str(ruta))


def nieve(carpeta, segundos=12, fps=30, copos=110):
    """Capa de nieve que cae, en PNG con transparencia, que se repite sin cortes cada `segundos`.
    Cada copo recorre la pantalla un número entero de veces por ciclo, así el último cuadro empalma con el primero."""
    import random
    carpeta = Path(carpeta); carpeta.mkdir(parents=True, exist_ok=True)
    r = random.Random(7)
    lista = []
    for _ in range(copos):
        vueltas = r.choice([1, 1, 2])                  # 1 = lento y chico (lejos), 2 = rápido y grande (cerca)
        rad = r.uniform(2.5, 4.5) if vueltas == 1 else r.uniform(5, 8)
        lista.append((r.uniform(0, W), r.uniform(0, H + 40), vueltas, rad, r.uniform(8, 26),
                      r.choice([1, 2, 3]), r.uniform(0, 2 * math.pi), r.uniform(0.45, 0.85)))
    n = segundos * fps
    for f in range(n):
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s)
        fase = f / n
        for x0, y0, vueltas, rad, amp, k, ph, alfa in lista:
            y = (y0 + fase * vueltas * (H + 40)) % (H + 40) - 20
            x = x0 + amp * math.sin(2 * math.pi * k * fase + ph)
            c.set_source_rgba(*NIEVE, alfa); c.arc(x, y, rad, 0, 2 * math.pi); c.fill()
        s.write_to_png(str(carpeta / f"{f:04d}.png"))
    return carpeta / "%04d.png"
