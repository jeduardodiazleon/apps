"""Lectura del tipo de cambio desde el TEXTO visible de una página.

Es el respaldo cuando el selector HTML de una casa deja de funcionar (porque rediseñaron su web):
busca etiquetas como "Compra" / "Venta" / "Quiero soles" / "Tú compras" y toma el número que
aparece justo después, igual que lo leería una persona.
"""

import re
import time

# Etiquetas por defecto (en minúsculas). Compra = lo que la casa paga por tus dólares.
ETIQUETAS_COMPRA = ["compra", "compramos", "tú vendes", "tu vendes", "dólares a soles", "dolares a soles",
                    "quiero soles", "vender dólares", "vender dolares"]
ETIQUETAS_VENTA = ["venta", "vendemos", "tú compras", "tu compras", "soles a dólares", "soles a dolares",
                   "quiero dólares", "quiero dolares", "comprar dólares", "comprar dolares"]

NUMERO = re.compile(r"(?<![\d.,])([1-9][.,]\d{2,4})")
VENTANA = 80          # caracteres después de la etiqueta donde se busca el número
RANGO = (2.5, 5.0)    # valores posibles de PEN por USD
MAX_SPREAD = 0.25


def _patron(et: str):
    return re.compile(r"(?<![a-záéíóúñ])" + re.escape(et) + r"(?![a-záéíóúñ])", re.I)


TODAS = [_patron(e) for e in ETIQUETAS_COMPRA + ETIQUETAS_VENTA]


def _candidatos(texto: str, etiquetas: list[str]) -> list[tuple[int, float]]:
    """(posición, valor) del primer número válido después de cada aparición de cada etiqueta.
    El número debe aparecer antes de cualquier otra etiqueta (si no, pertenece a esa otra)."""
    out = []
    for et in etiquetas:
        for m in _patron(et).finditer(texto):
            tramo = texto[m.end():m.end() + VENTANA]
            cortes = [x.start() for p in TODAS for x in p.finditer(tramo)]
            if cortes:
                tramo = tramo[:min(cortes)]
            for n in NUMERO.finditer(tramo):
                v = float(n.group(1).replace(",", "."))
                if RANGO[0] <= v <= RANGO[1]:
                    out.append((m.start(), v))
                    break
    return out


def leer_tc_de_texto(texto: str, etiquetas_compra=None, etiquetas_venta=None):
    """Devuelve (compra, venta) o None. Elige el par compra/venta más cercano entre sí en la página."""
    texto = re.sub(r"\s+", " ", texto or "")
    cs = _candidatos(texto, etiquetas_compra or ETIQUETAS_COMPRA)
    vs = _candidatos(texto, etiquetas_venta or ETIQUETAS_VENTA)
    mejor = None
    for pc, c in cs:
        for pv, v in vs:
            if c < v and v - c <= MAX_SPREAD:
                d = abs(pc - pv)
                if mejor is None or d < mejor[0]:
                    mejor = (d, c, v)
    return (mejor[1], mejor[2]) if mejor else None


JS_TEXTO = """
let t = document.body ? document.body.innerText : '';
document.querySelectorAll('input, output').forEach(e => {
  const lab = (e.getAttribute('aria-label') || e.getAttribute('placeholder') || e.name || '');
  if (e.value) t += '\\n' + lab + ' ' + e.value;
});
return t;
"""


def texto_pagina(driver) -> str:
    try:
        return driver.execute_script(JS_TEXTO) or ""
    except Exception:
        return ""


def esperar_tc_texto(driver, espera: float = 25, etiquetas_compra=None, etiquetas_venta=None):
    """Revisa el texto de la página cada segundo hasta encontrar compra y venta (o agotar la espera)."""
    fin = time.time() + espera
    while True:
        par = leer_tc_de_texto(texto_pagina(driver), etiquetas_compra, etiquetas_venta)
        if par or time.time() > fin:
            return par
        time.sleep(1)


def diagnostico(driver) -> str:
    """Resumen corto de lo que muestra la página (para el log cuando falla)."""
    try:
        titulo = driver.title
    except Exception:
        titulo = "?"
    t = re.sub(r"\s+", " ", texto_pagina(driver))[:160]
    return f"título='{titulo}' texto='{t}'"
