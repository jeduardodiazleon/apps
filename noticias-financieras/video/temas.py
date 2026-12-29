"""Ediciones especiales del video según las fechas del Perú.

Cada tema cambia solo la ambientación (colores, adorno, animación, música, saludo y despedida);
las noticias quedan igual. Se elige solo por la fecha; VIDEO_TEMA=<clave>|ninguno lo fuerza.

Para agregar una fecha: añade una entrada en TEMAS y su regla en `fechas_del_anio`.
"""
import json
from datetime import date, timedelta
from pathlib import Path

# Colores
ORO = (0.98, 0.74, 0.18); ROJO = (0.93, 0.25, 0.28); VERDE = (0.18, 0.72, 0.42); BLANCO = (1, 1, 1)
ROSA = (1.0, 0.45, 0.65); MORADO = (0.62, 0.42, 0.90); CELESTE = (0.40, 0.70, 1.0); PLATA = (0.82, 0.86, 0.92)
NARANJA = (1.0, 0.58, 0.20)

# Claves de cada tema:
#   etiqueta: 2 líneas arriba a la derecha · icono: arbol|estallido|corazon|lazo|estrella|bandera|sol|flor|notas
#   color: color del saludo en pantalla · adorno: luces|banderines|None · banderines: colores
#   capa: nieve|confeti|fuegos|petalos|destellos|None (animación encima) · capa_colores
#   musica: navidad|festivo|sobrio|None · titulo / cierre / cierre_sub: textos en pantalla
#   saludo / despedida: lo que dice la voz al inicio y al final ({anio} = año)
TEMAS = {
    "anio_nuevo": dict(
        etiqueta=("Feliz", "{anio}"), icono="estallido", color=ORO, adorno="banderines", banderines=[ORO, PLATA],
        capa="fuegos", capa_colores=[ORO, ROJO, CELESTE, VERDE, ROSA], musica="festivo",
        titulo="¡Feliz Año Nuevo!", cierre="¡Feliz {anio}!", cierre_sub="Que sea un año próspero",
        saludo="¡Feliz Año Nuevo {anio}!", despedida="¡Que tengas un {anio} lleno de prosperidad!"),
    "fin_de_anio": dict(
        etiqueta=("Fin de", "año"), icono="estallido", color=ORO, adorno="banderines", banderines=[ORO, PLATA],
        capa="destellos", capa_colores=[ORO, PLATA], musica="festivo",
        titulo="¡Feliz fin de año!", cierre="¡Feliz Año Nuevo!", cierre_sub="Nos vemos en {anio_sig}",
        saludo="Hoy despedimos el {anio}, ¡feliz fin de año!", despedida="¡Feliz Año Nuevo, y nos vemos en el {anio_sig}!"),
    "amor": dict(
        etiqueta=("Amor y", "amistad"), icono="corazon", color=ROSA, adorno=None,
        capa="petalos", capa_colores=[ROJO, ROSA, (1, 0.7, 0.8)], musica="festivo",
        titulo="¡Feliz Día del Amor!", cierre="¡Feliz Día del Amor!", cierre_sub="y de la Amistad",
        saludo="¡Feliz Día del Amor y la Amistad!", despedida="¡Feliz Día del Amor y la Amistad!"),
    "semana_santa": dict(
        etiqueta=("Semana", "Santa"), icono="lazo", color=MORADO, adorno=None,
        capa=None, musica="sobrio",
        titulo="Semana Santa", cierre="Feliz Semana Santa", cierre_sub="Disfruta del feriado en familia",
        saludo="Te deseamos una tranquila Semana Santa.", despedida="Que pases una tranquila Semana Santa."),
    "trabajo": dict(
        etiqueta=("Día del", "Trabajo"), icono="estrella", color=ORO, adorno="banderines", banderines=[ORO, ROJO],
        capa="destellos", capa_colores=[ORO], musica="festivo",
        titulo="¡Feliz Día del Trabajo!", cierre="¡Feliz Día del Trabajo!", cierre_sub="a todos los que hacen grande al Perú",
        saludo="¡Feliz Día del Trabajo!", despedida="¡Feliz Día del Trabajo!"),
    "madre": dict(
        etiqueta=("Día de la", "Madre"), icono="flor", color=ROSA, adorno=None,
        capa="petalos", capa_colores=[ROSA, (1, 0.7, 0.8), BLANCO], musica="festivo",
        titulo="¡Feliz Día, mamá!", cierre="¡Feliz Día de la Madre!", cierre_sub="a todas las mamás del Perú",
        saludo="¡Feliz Día de la Madre!", despedida="¡Feliz día a todas las mamás!"),
    "bandera": dict(
        etiqueta=("Día de la", "Bandera"), icono="bandera", color=ROJO, adorno="banderines", banderines=[ROJO, BLANCO],
        capa=None, musica=None,
        titulo="Día de la Bandera", cierre="Día de la Bandera", cierre_sub="y de la Batalla de Arica",
        saludo="Hoy celebramos el Día de la Bandera.", despedida="¡Feliz Día de la Bandera!"),
    "padre": dict(
        etiqueta=("Día del", "Padre"), icono="estrella", color=CELESTE, adorno=None,
        capa="destellos", capa_colores=[CELESTE, ORO], musica="festivo",
        titulo="¡Feliz Día, papá!", cierre="¡Feliz Día del Padre!", cierre_sub="a todos los papás del Perú",
        saludo="¡Feliz Día del Padre!", despedida="¡Feliz día a todos los papás!"),
    "inti_raymi": dict(
        etiqueta=("Inti", "Raymi"), icono="sol", color=NARANJA, adorno=None,
        capa="destellos", capa_colores=[ORO, NARANJA], musica="festivo",
        titulo="¡Feliz Inti Raymi!", cierre="¡Feliz Inti Raymi!", cierre_sub="y Día del Campesino",
        saludo="¡Feliz Inti Raymi y Día del Campesino!", despedida="¡Feliz Inti Raymi!"),
    "fiestas_patrias": dict(
        etiqueta=("Fiestas", "Patrias"), icono="bandera", color=ROJO, adorno="banderines", banderines=[ROJO, BLANCO],
        capa="confeti", capa_colores=[ROJO, BLANCO], musica="festivo",
        titulo="¡Felices Fiestas Patrias!", cierre="¡Viva el Perú!", cierre_sub="Felices Fiestas Patrias",
        saludo="¡Felices Fiestas Patrias!", despedida="¡Felices Fiestas Patrias, y viva el Perú!"),
    "santa_rosa": dict(
        etiqueta=("Santa Rosa", "de Lima"), icono="flor", color=ROSA, adorno=None,
        capa="petalos", capa_colores=[ROSA, ROJO], musica=None,
        titulo="Santa Rosa de Lima", cierre="Feliz día de Santa Rosa", cierre_sub="Disfruta del feriado",
        saludo="Hoy es el día de Santa Rosa de Lima.", despedida="¡Feliz día de Santa Rosa de Lima!"),
    "senor_milagros": dict(
        etiqueta=("Mes", "morado"), icono="lazo", color=MORADO, adorno=None,
        capa=None, musica="sobrio",
        titulo="Octubre, mes morado", cierre="Mes del Señor", cierre_sub="de los Milagros",
        saludo="Hoy, en este mes morado, sale en procesión el Señor de los Milagros.", despedida="Que tengas un buen día."),
    "criolla": dict(
        etiqueta=("Canción", "Criolla"), icono="notas", color=ORO, adorno="banderines", banderines=[ROJO, BLANCO],
        capa="destellos", capa_colores=[ORO, ROJO], musica="festivo",
        titulo="¡Feliz Día de la Canción Criolla!", cierre="¡Viva la música criolla!", cierre_sub="Feliz Día de la Canción Criolla",
        saludo="¡Feliz Día de la Canción Criolla!", despedida="¡Feliz Día de la Canción Criolla!"),
    "navidad": dict(
        etiqueta=("Edición", "navideña"), icono="arbol", color=ROJO, adorno="luces",
        capa="nieve", musica="navidad", nieve_suelo=True,
        titulo="¡Feliz Navidad!", cierre="¡Feliz Navidad!", cierre_sub="y un próspero año nuevo",
        saludo="¡Feliz Navidad!",
        despedida="¡Feliz Navidad para ti y tu familia, y nos vemos en el próximo!"),
    # Feriados nacionales más sobrios: solo una etiqueta y una mención
    "feriado": dict(
        etiqueta=("Feriado", "nacional"), icono="estrella", color=ORO, adorno=None, capa=None, musica=None,
        titulo="{motivo}", cierre="¡Hasta pronto!", cierre_sub="Disfruta del feriado",
        saludo="Hoy es feriado por {motivo_hablado}.", despedida="¡Que disfrutes el feriado!"),
}

# Feriados nacionales sin tema propio (fecha → motivo en pantalla, motivo dicho)
FERIADOS_SIMPLES = {
    (6, 29): ("San Pedro y San Pablo", "San Pedro y San Pablo"),
    (7, 23): ("Día de la Fuerza Aérea", "el Día de la Fuerza Aérea del Perú"),
    (8, 6): ("Batalla de Junín", "la Batalla de Junín"),
    (10, 8): ("Combate de Angamos", "el Combate de Angamos"),
    (11, 1): ("Todos los Santos", "el Día de Todos los Santos"),
    (12, 8): ("Inmaculada Concepción", "la Inmaculada Concepción"),
    (12, 9): ("Batalla de Ayacucho", "la Batalla de Ayacucho"),
}


def pascua(anio: int) -> date:
    """Domingo de Resurrección (algoritmo de Meeus/Jones/Butcher)."""
    a = anio % 19; b, c = divmod(anio, 100); d, e = divmod(b, 4); f = (b + 8) // 25; g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30; i, k = divmod(c, 4); l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451; mes = (h + l - 7 * m + 114) // 31; dia = (h + l - 7 * m + 114) % 31 + 1
    return date(anio, mes, dia)


def domingo_n(anio, mes, n):
    d = date(anio, mes, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)  # primer domingo
    return d + timedelta(weeks=n - 1)


def fechas_del_anio(anio: int) -> dict:
    """{date: clave}. Si dos coinciden, gana la que se pone después."""
    f = {}
    for (mes, dia), _ in FERIADOS_SIMPLES.items():
        f[date(anio, mes, dia)] = "feriado"
    p = pascua(anio)
    f[p - timedelta(days=3)] = f[p - timedelta(days=2)] = "semana_santa"   # Jueves y Viernes Santo
    f[date(anio, 1, 1)] = "anio_nuevo"
    f[date(anio, 2, 14)] = "amor"
    f[date(anio, 5, 1)] = "trabajo"
    f[domingo_n(anio, 5, 2)] = "madre"
    f[date(anio, 6, 7)] = "bandera"
    f[domingo_n(anio, 6, 3)] = "padre"
    f[date(anio, 6, 24)] = "inti_raymi"
    f[date(anio, 7, 28)] = f[date(anio, 7, 29)] = "fiestas_patrias"
    f[date(anio, 8, 30)] = "santa_rosa"
    f[date(anio, 10, 18)] = f[date(anio, 10, 28)] = "senor_milagros"
    f[date(anio, 10, 31)] = "criolla"
    f[date(anio, 12, 24)] = f[date(anio, 12, 25)] = "navidad"
    f[date(anio, 12, 31)] = "fin_de_anio"
    return f


OFICIALES = Path(__file__).resolve().parents[1] / "data" / "feriados"


def oficiales(anio: int) -> dict:
    """{date: (nombre, tipo)} del calendario oficial que guarda feriados_oficiales.py (vacío si no hay)."""
    p = OFICIALES / f"{anio}.json"
    if not p.exists():
        return {}
    try:
        datos = json.loads(p.read_text(encoding="utf-8"))
        return {date.fromisoformat(x["fecha"]): (x["nombre"], x.get("tipo", "feriado")) for x in datos.get("feriados", [])}
    except Exception as e:  # un archivo dañado nunca debe frenar el video
        print(f"  ! No pude leer {p.name}: {e}")
        return {}


def tema_de(fecha: str, forzar: str = "") -> dict | None:
    """Devuelve el tema del día (con los textos ya completados) o None.
    Orden: VIDEO_TEMA > calendario propio (fechas_del_anio) > feriado o día no laborable oficial nuevo."""
    d = date.fromisoformat(fecha)
    forzar = (forzar or "").strip().lower()
    if forzar == "ninguno":
        return None
    clave = forzar or fechas_del_anio(d.year).get(d)
    motivo, motivo_hablado = FERIADOS_SIMPLES.get((d.month, d.day), ("Feriado", "feriado"))
    tipo = "feriado"
    if not clave and d in oficiales(d.year):  # feriado o no laborable que el calendario propio no conoce
        nombre, tipo = oficiales(d.year)[d]
        clave, motivo, motivo_hablado = "feriado", nombre, nombre
    if not clave or clave not in TEMAS:
        return None
    reemplazos = {"anio": str(d.year), "anio_sig": str(d.year + 1), "motivo": motivo, "motivo_hablado": motivo_hablado}
    t = {"clave": clave}
    if clave == "feriado" and tipo == "no_laborable":
        t.update(TEMAS["feriado"], etiqueta=("Día no", "laborable"), saludo="Hoy es día no laborable por {motivo_hablado}.",
                 despedida="¡Que tengas un buen día!", cierre_sub="Que tengas un buen día")
    for k, v in {**TEMAS[clave], **{k: v for k, v in t.items() if k != "clave"}}.items():
        if isinstance(v, str):
            v = v.format(**reemplazos)
        elif isinstance(v, tuple) and all(isinstance(x, str) for x in v):
            v = tuple(x.format(**reemplazos) for x in v)
        t[k] = v
    return t
