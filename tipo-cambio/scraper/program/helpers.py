"""Variables, constantes y funciones utilizadas en el modulo."""

from pathlib import Path
import pandas as pd
from selenium.webdriver.common.by import By

# ── Directorio raiz del proyecto (carpeta que contiene casasdecambio/) ───────
BASE_DIR = Path(__file__).resolve().parent.parent

# ── Directorios de salida ────────────────────────────────────────────────────
DATA_DIR        = BASE_DIR / "data"
LOGS_DIR        = BASE_DIR / "logs"
SCREENSHOTS_DIR = BASE_DIR / "screenshots"

# Crear carpetas si no existen
for _d in (DATA_DIR, LOGS_DIR, SCREENSHOTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ── Matriz de casas de cambio ────────────────────────────────────────────────
MATRIZ = pd.DataFrame(
    columns=["Casa", "Link", "Tipo_Find", "Palabra_buy", "Palabra_sell", "No_buy", "No_sell", "Sleep"])

SECUREX      = ["Securex",      "https://securex.pe/",                     By.ID,         "item_compra",                    "item_venta",                     0, 0, 10]
TKAMBIO      = ["Tkambio",      "https://tkambio.com/",                    By.CLASS_NAME, "exchange-rate",                  "exchange-rate",                  0, 1,  3]
ACOMO        = ["Acomo",        "https://acomo.com.pe/",                   By.ID,         "current_bid",                    "current_offer",                  0, 0,  2]
TUCAMBISTA   = ["Tucambista",   "https://www.tucambista.pe/",              By.CLASS_NAME, "styles_exchange-tc__i_VIj",      "styles_exchange-tc__i_VIj",      0, 1,  1]
CAMBIAFX     = ["CambiaFX",     "https://cambiafx.pe/",                    By.CLASS_NAME, "txt_venta",                      "txt_compra",                     0, 0,  1]
CAMBIOSEGURO = ["Cambioseguro", "https://cambioseguro.com/",               By.CLASS_NAME, "value-rate",                     "value-rate",                     0, 1,  1]
KAMBISTA     = ["Kambista",     "https://kambista.com/",                   By.ID,         "valcompra",                      "valventa",                       0, 0,  1]
REXTIE       = ["Rextie",       "https://www.rextie.com/",                 By.CLASS_NAME, "amount",                         "amount",                         0, 1, 10]
BILLEX       = ["Billex",       "https://www.billex.pe/",                  By.ID,         "value-sell",                     "value-buy",                      0, 0, 10]
DOLLARHOUSE  = ["DollarHouse",  "https://app.dollarhouse.pe/calculadora",  By.ID,         "buy-exchange-rate",               "sell-exchange-rate",             0, 0,  1]
FIRBID       = ["Firbid",       "https://www.firbid.com/",                 By.CLASS_NAME, "sub-number",                     "sub-number",                     2, 3,  1]

# Casas sin selector: se leen solo desde el texto visible ("Compra 3.45 / Venta 3.48"). Sleep = espera extra en s.
WESTERNUNION  = ["Western Union",  "https://westernunionperu.pe/cambiodemoneda", By.ID, "", "", 0, 0, 15]
CAMBIOMUNDIAL = ["Cambio Mundial", "https://www.cambiomundial.com/",            By.ID, "", "", 0, 0, 15]
CHASKIDOLAR   = ["Chaski Dólar",   "https://chaskidolar.com/",                  By.ID, "", "", 0, 0, 15]
DOLAREX       = ["Dolarex",        "https://dolarex.pe/",                       By.ID, "", "", 0, 0, 15]

casas = [ACOMO, BILLEX, CAMBIAFX, CAMBIOSEGURO, DOLLARHOUSE, FIRBID,
         KAMBISTA, REXTIE, SECUREX, TKAMBIO, TUCAMBISTA,
         WESTERNUNION, CAMBIOMUNDIAL, CHASKIDOLAR, DOLAREX]

for casa in casas:
    MATRIZ.loc[len(MATRIZ)] = casa

MATRIZ = MATRIZ.set_index(["Casa"])


def extractor(texto: str) -> float:
    """Extrae tipo de cambio de una cadena de texto.

    Parameters
    ----------
    texto : str
        Cadena de texto que contiene el tipo de cambio.

    Returns
    -------
    float
        Tipo de cambio extraido.
    """
    ubi_punto = texto.find(".")
    tipo_cambio = texto[ubi_punto - 1] + "." + texto[ubi_punto + 1:ubi_punto + 4]
    return float(tipo_cambio)
