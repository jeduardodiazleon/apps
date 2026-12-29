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
TEMA = None  # None o un tema de temas.py (dict): lo fija generar_video según la fecha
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
    if TEMA and TEMA.get("clave") == "navidad":
        _navidad_fondo(c)
    c.set_source_rgb(*GOLD); c.rectangle(80, 110, 14, 60); c.fill()
    txt(c, "PULSO FINANCIERO", 112, 160, 40, WHITE, bold=True)
    txt(c, fecha_escrita, 80, 230, 32, MUTED)
    if TEMA:
        _marco(c, TEMA)
    return s, c


# ---------- ediciones especiales (temas.py) ----------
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


def _corazon(c, x, y, r, col):
    c.new_path(); c.move_to(x, y + r * 0.9)
    c.curve_to(x - r * 1.6, y - r * 0.1, x - r * 0.8, y - r * 1.3, x, y - r * 0.45)
    c.curve_to(x + r * 0.8, y - r * 1.3, x + r * 1.6, y - r * 0.1, x, y + r * 0.9)
    c.close_path(); c.set_source_rgb(*col); c.fill()


def icono(c, nombre, x, y, h, col):
    """Dibuja el adorno del tema; (x, y) = base centrada, h = alto aproximado."""
    cy = y - h / 2
    if nombre == "arbol":
        arbol(c, x, y, h)
    elif nombre == "estrella":
        _estrella(c, x, cy, h * 0.5, col)
    elif nombre == "corazon":
        _corazon(c, x, cy, h * 0.42, col)
    elif nombre == "estallido":  # fuego artificial
        for i in range(12):
            a = i * math.pi / 6
            c.set_source_rgb(*[GOLD, ROJO, (0.4, 0.7, 1.0), VERDE][i % 4]); c.set_line_width(h * 0.05)
            c.move_to(x + math.cos(a) * h * 0.12, cy + math.sin(a) * h * 0.12)
            c.line_to(x + math.cos(a) * h * 0.45, cy + math.sin(a) * h * 0.45); c.stroke()
            c.arc(x + math.cos(a) * h * 0.5, cy + math.sin(a) * h * 0.5, h * 0.035, 0, 2 * math.pi); c.fill()
    elif nombre == "sol":
        c.set_source_rgb(*col)
        for i in range(16):
            a = i * math.pi / 8; l = 0.48 if i % 2 == 0 else 0.38
            c.move_to(x + math.cos(a - 0.12) * h * 0.26, cy + math.sin(a - 0.12) * h * 0.26)
            c.line_to(x + math.cos(a) * h * l, cy + math.sin(a) * h * l)
            c.line_to(x + math.cos(a + 0.12) * h * 0.26, cy + math.sin(a + 0.12) * h * 0.26); c.close_path(); c.fill()
        c.set_source_rgb(*GOLD); c.arc(x, cy, h * 0.25, 0, 2 * math.pi); c.fill()
    elif nombre == "flor":
        for i in range(5):
            a = -math.pi / 2 + i * 2 * math.pi / 5
            c.set_source_rgb(*col); c.arc(x + math.cos(a) * h * 0.2, cy + math.sin(a) * h * 0.2, h * 0.18, 0, 2 * math.pi); c.fill()
        c.set_source_rgb(*GOLD); c.arc(x, cy, h * 0.13, 0, 2 * math.pi); c.fill()
    elif nombre == "lazo":  # cinta de solidaridad
        c.set_source_rgb(*col); c.set_line_width(h * 0.14); c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.move_to(x - h * 0.22, y - h * 0.05); c.curve_to(x + h * 0.25, cy - h * 0.1, x + h * 0.25, cy - h * 0.55, x, cy - h * 0.45)
        c.curve_to(x - h * 0.25, cy - h * 0.55, x - h * 0.25, cy - h * 0.1, x + h * 0.22, y - h * 0.05); c.stroke()
        c.set_line_cap(cairo.LINE_CAP_BUTT)
    elif nombre == "bandera":  # bandera del Perú en su asta
        c.set_source_rgb(0.85, 0.85, 0.88); c.rectangle(x - h * 0.42, y - h, h * 0.05, h); c.fill()
        fw, fh = h * 0.75, h * 0.5; fx, fy = x - h * 0.37, y - h
        for k, col_ in enumerate([ROJO, WHITE, ROJO]):
            c.set_source_rgb(*col_); c.rectangle(fx + k * fw / 3, fy, fw / 3 + 0.5, fh); c.fill()
    elif nombre == "notas":
        c.set_source_rgb(*col)
        for dx, dy in [(-0.2, 0.15), (0.2, 0.05)]:
            c.save(); c.translate(x + dx * h, y - h * 0.12 - dy * h); c.scale(1.3, 1); c.arc(0, 0, h * 0.11, 0, 2 * math.pi); c.restore(); c.fill()
            c.rectangle(x + dx * h + h * 0.1, y - h * 0.95 - dy * h + h * 0.05, h * 0.05, h * 0.78); c.fill()
        c.move_to(x - h * 0.05, y - h * 0.95); c.line_to(x + h * 0.35, y - h * 1.05)
        c.line_to(x + h * 0.35, y - h * 0.9); c.line_to(x - h * 0.05, y - h * 0.8); c.close_path(); c.fill()


def _luces(c):
    c.set_source_rgba(0.12, 0.35, 0.2, 1); c.set_line_width(5)
    tramos = 4; ancho_t = W / tramos; pts = []
    for k in range(tramos):
        for i in range(0, 13):
            t = i / 12; pts.append((k * ancho_t + t * ancho_t, 26 + 46 * math.sin(math.pi * t)))
    c.move_to(*pts[0]); [c.line_to(*p) for p in pts[1:]]; c.stroke()
    colores = [ROJO, GOLD, VERDE, (0.35, 0.65, 1.0)]
    for j, (xx, yy) in enumerate(pts[3::4]):
        col = colores[j % 4]
        g = cairo.RadialGradient(xx, yy + 14, 2, xx, yy + 14, 34)
        g.add_color_stop_rgba(0, *col, 0.55); g.add_color_stop_rgba(1, *col, 0)
        c.set_source(g); c.arc(xx, yy + 14, 34, 0, 2 * math.pi); c.fill()
        c.set_source_rgb(*col); c.save(); c.translate(xx, yy + 14); c.scale(1, 1.35)
        c.arc(0, 0, 10, 0, 2 * math.pi); c.restore(); c.fill()


def _banderines(c, colores):
    c.set_source_rgba(1, 1, 1, 0.5); c.set_line_width(3)
    tramos = 3; ancho_t = W / tramos; n = 0
    for k in range(tramos):
        c.move_to(k * ancho_t, 18)
        c.curve_to(k * ancho_t + ancho_t / 3, 70, k * ancho_t + 2 * ancho_t / 3, 70, (k + 1) * ancho_t, 18); c.stroke()
        for i in range(1, 7):
            t = i / 7; xx = k * ancho_t + t * ancho_t; yy = 18 + 52 * 4 * t * (1 - t) * 0.75
            c.set_source_rgb(*colores[n % len(colores)]); n += 1
            c.move_to(xx - 22, yy); c.line_to(xx + 22, yy); c.line_to(xx, yy + 52); c.close_path(); c.fill()
        c.set_source_rgba(1, 1, 1, 0.5)


def _marco(c, t):
    if t.get("adorno") == "luces":
        _luces(c)
    elif t.get("adorno") == "banderines":
        _banderines(c, t.get("banderines") or [GOLD, WHITE])
    icono(c, t["icono"], 950, 215, 125, t["color"])
    l1, l2 = t["etiqueta"]
    txt(c, l1, 815, 158, 30, GOLD, bold=True, anchor="c", maxw=200)
    txt(c, l2, 815, 194, 30, GOLD, bold=True, anchor="c", maxw=200)
    if t.get("nieve_suelo"):
        c.set_source_rgb(*NIEVE); c.move_to(0, H)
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
    if TEMA:
        txt(c, TEMA["titulo"], 80, 610, 84, TEMA["color"], bold=True, maxw=920)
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
    if TEMA:
        icono(c, TEMA["icono"], 540, 640, 300, TEMA["color"])
        txt(c, TEMA["cierre"], 540, 770, 96, TEMA["color"], bold=True, anchor="c", maxw=920)
        txt(c, TEMA["cierre_sub"], 540, 860, 46, WHITE, anchor="c", maxw=920)
    else:
        txt(c, "¡Hasta pronto!", 540, 850, 96, WHITE, bold=True, anchor="c")
    c.set_source_rgb(*GOLD); rr(c, 290, 960, 500, 110, 55); c.fill()
    txt(c, "Suscríbete", 540, 1035, 52, NAVY, bold=True, anchor="c")
    bloque(c, "Información referencial; no constituye asesoría financiera. Consulta siempre la nota original.",
           130, 1250, 34, MUTED, 820, 3)
    s.write_to_png(str(ruta))



def capa(t, carpeta, segundos=12, fps=30):
    """Animación del tema en PNG con transparencia, que se repite sin cortes cada `segundos`.
    Todo movimiento da un número entero de vueltas por ciclo, así el último cuadro empalma con el primero."""
    import random
    tipo = (t or {}).get("capa")
    if not tipo:
        return None
    carpeta = Path(carpeta); carpeta.mkdir(parents=True, exist_ok=True)
    cols = (t or {}).get("capa_colores") or [NIEVE]
    r = random.Random(7); n = segundos * fps; HH = H + 80
    if tipo in ("nieve", "confeti", "petalos"):
        cant = {"nieve": 110, "confeti": 90, "petalos": 45}[tipo]
        cosas = []
        for _ in range(cant):
            v = r.choice([1, 1, 2])
            tam = (r.uniform(2.5, 4.5) if v == 1 else r.uniform(5, 8)) if tipo == "nieve" else \
                  (r.uniform(7, 11) if tipo == "confeti" else r.uniform(10, 16))
            cosas.append(dict(x=r.uniform(0, W), y=r.uniform(0, HH), v=v, tam=tam, amp=r.uniform(8, 30),
                              k=r.choice([1, 2, 3]), ph=r.uniform(0, 6.28), giro=r.choice([-2, -1, 1, 2]),
                              col=r.choice(cols), a=r.uniform(0.5, 0.9)))
    elif tipo == "fuegos":
        cosas = [dict(x=r.uniform(120, W - 120), y=r.uniform(380, 1500), t0=r.uniform(0, 1), dur=r.uniform(0.16, 0.24),
                      col=r.choice(cols), rad=r.uniform(120, 220), rayos=r.choice([14, 18, 24])) for _ in range(9)]
    elif tipo == "destellos":
        cosas = [dict(x=r.uniform(0, W), y=r.uniform(260, H - 120), k=r.choice([1, 2, 3]), ph=r.uniform(0, 6.28),
                      tam=r.uniform(6, 14), col=r.choice(cols)) for _ in range(40)]
    for f in range(n):
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s); fase = f / n
        if tipo in ("nieve", "confeti", "petalos"):
            for o in cosas:
                y = (o["y"] + fase * o["v"] * HH) % HH - 40
                x = o["x"] + o["amp"] * math.sin(2 * math.pi * o["k"] * fase + o["ph"])
                if tipo == "nieve":
                    c.set_source_rgba(*NIEVE, o["a"]); c.arc(x, y, o["tam"], 0, 2 * math.pi); c.fill()
                    continue
                c.save(); c.translate(x, y); c.rotate(2 * math.pi * o["giro"] * fase + o["ph"])
                if tipo == "confeti":  # papelito que gira (se achica en un eje para simular el volteo)
                    c.scale(1, 0.25 + 0.75 * abs(math.cos(2 * math.pi * o["giro"] * fase + o["ph"])))
                    c.set_source_rgba(*o["col"], 0.95); c.rectangle(-o["tam"], -o["tam"] * 0.6, o["tam"] * 2, o["tam"] * 1.2); c.fill()
                else:  # pétalo
                    c.scale(1, 0.55); c.set_source_rgba(*o["col"], o["a"]); c.arc(0, 0, o["tam"], 0, 2 * math.pi); c.fill()
                c.restore()
        elif tipo == "fuegos":
            for o in cosas:
                p = (fase * 2 + o["t0"]) % 1          # dos estallidos por ciclo (cada 6 s)
                if p > o["dur"] * 2:
                    continue
                q = p / (o["dur"] * 2)                # 0..1 dentro de la explosión
                rad = o["rad"] * (1 - (1 - q) ** 2); alfa = (1 - q) ** 1.5
                for i in range(o["rayos"]):
                    a = 2 * math.pi * i / o["rayos"]
                    px, py = o["x"] + math.cos(a) * rad, o["y"] + math.sin(a) * rad + 60 * q * q
                    c.set_source_rgba(*o["col"], alfa); c.arc(px, py, 5 * (1 - q) + 2, 0, 2 * math.pi); c.fill()
                    c.set_source_rgba(*o["col"], alfa * 0.4); c.set_line_width(3)
                    c.move_to(o["x"] + math.cos(a) * rad * 0.6, o["y"] + math.sin(a) * rad * 0.6 + 30 * q * q)
                    c.line_to(px, py); c.stroke()
        elif tipo == "destellos":
            for o in cosas:
                a = max(0.0, math.sin(2 * math.pi * o["k"] * fase + o["ph"])) ** 3
                if a < 0.02:
                    continue
                c.save(); c.translate(o["x"], o["y"]); c.set_source_rgba(*o["col"], a)
                for rot in (0, math.pi / 2):
                    c.save(); c.rotate(rot); c.scale(1, 0.18); c.arc(0, 0, o["tam"] * 2.2, 0, 2 * math.pi); c.restore(); c.fill()
                c.arc(0, 0, o["tam"] * 0.35, 0, 2 * math.pi); c.fill(); c.restore()
        s.write_to_png(str(carpeta / f"{f:04d}.png"))
    return carpeta / "%04d.png"
