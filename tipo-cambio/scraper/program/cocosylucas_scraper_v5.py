"""Extraccion, procesamiento y exportacion de tipos de cambio de Cocos y Lucas."""

import logging
import pandas as pd
from datetime import datetime
from time import sleep, time
from selenium.webdriver.common.by import By
from program.utilidades import obtener_driver, obtener_fecha_uid, obtener_tiempo_transcurrido
from program.models import TipoCambio
from program.helpers import DATA_DIR, SCREENSHOTS_DIR, extractor

logger = logging.getLogger('FIN120_2630_CasasDeCambio')


class CocosyLucasScraper:
    """Scraper de tipos de cambio de Cocos y Lucas (BCP).

    Parameters
    ----------
    headless : bool, default True
        Habilitar modo headless de Selenium.

    Attributes
    ----------
    nombre : str
        Nombre de la casa de cambio.
    url : str
        URL de la pagina.
    driver : WebDriver or None
        Driver de Selenium.
    tipo_cambio : TipoCambio or None
        Resultado de la extraccion.
    error : bool
        Indica si hubo error en la extraccion.
    data : pd.DataFrame
        DataFrame con el resultado.
    """

    def __init__(self, headless=True):
        self.headless    = headless
        self.nombre      = 'Cocos y Lucas'
        self.url         = 'https://www.cocosylucasbcp.com/'
        self.driver      = None
        self.tipo_cambio = None
        self.error       = False
        self.data        = pd.DataFrame()

    # ── Flujo principal ─────────────────────────────────────────────

    def ejecutar(self):
        """Ejecuta el proceso completo."""
        self.extraer_datos()
        if self.error:
            logger.info('Reintentando Cocos y Lucas...')
            self.extraer_datos()
        self.procesar_datos()
        self.exportar_datos()

    # ── Extraccion ──────────────────────────────────────────────────

    def extraer_datos(self):
        """Extrae TC compra y venta de Cocos y Lucas."""
        inicio = time()
        if self.driver is None:
            self.driver = obtener_driver(headless=self.headless)
        logger.info('Extrayendo datos de Cocos y Lucas...')

        try:
            extraccion_inicio = datetime.now()
            self.driver.get(self.url)
            sleep(2)

            # Aceptar cookies
            try:
                self.driver.find_elements(By.CLASS_NAME, "bcp_btn_aceptar")[0].click()
            except Exception:
                pass  # El banner puede no aparecer siempre

            # Ingresar DNI
            try:
                self.driver.find_elements(By.NAME, "bcp-input-2")[0].send_keys(87654322)
                sleep(3)
                self.driver.find_elements(By.TAG_NAME, "button")[0].click()
                sleep(5)
            except Exception as e:
                logger.debug(f'Error al ingresar DNI: {e}')
                self.capturar_pantalla()

            # TC Venta
            try:
                tc_venta = self.driver.find_elements(
                    By.NAME, "exchange-rate-type-div-change-sale")[1].text
                tc_venta = extractor(tc_venta)
                logger.debug(f'TC Venta extraido: {tc_venta}')
            except Exception as e:
                logger.debug(f'Error al extraer TC Venta: {e}')
                self.capturar_pantalla()
                raise

            # TC Compra
            try:
                tc_compra = self.driver.find_elements(
                    By.NAME, "exchange-rate-type-div-change-purchase")[0].text
                tc_compra = extractor(tc_compra)
                logger.debug(f'TC Compra extraido: {tc_compra}')
            except Exception as e:
                logger.debug(f'Error al extraer TC Compra: {e}')
                self.capturar_pantalla()
                raise

            # Guardar resultado
            tiempo   = extraccion_inicio.strftime('%d-%m-%y %I:%M %p')
            spread   = f'{(tc_venta - tc_compra):.4f}'
            duracion = obtener_tiempo_transcurrido(extraccion_inicio, datetime.now())
            self.tipo_cambio = TipoCambio(
                tiempo=tiempo, casa=self.nombre,
                tc_compra=tc_compra, tc_venta=tc_venta,
                spread=spread, duracion=duracion
            )
            self.error = False

        except Exception:
            self.error = True
            self.tipo_cambio = None
            logger.info('Hubo un error al extraer tipo de cambio de Cocos y Lucas.')
        finally:
            self.driver.quit()
            self.driver = None

        if self.tipo_cambio:
            self.data = pd.DataFrame([self.tipo_cambio.model_dump()])
            logger.info(f'TC Compra: {self.tipo_cambio.tc_compra}')
            logger.info(f'TC Venta:  {self.tipo_cambio.tc_venta}')

        logger.info(f'Tiempo de ejecucion: {obtener_tiempo_transcurrido(inicio, time())}')

    # ── Procesamiento y exportacion ─────────────────────────────────

    def procesar_datos(self):
        """Normaliza columnas del DataFrame."""
        if not self.data.empty:
            self.data.columns = self.data.columns.str.title()

    def exportar_datos(self):
        """Exporta datos al CSV diario en la carpeta data/."""
        if not self.data.empty:
            fecha_uid = obtener_fecha_uid(hora=False, ms=False)
            ruta = DATA_DIR / f'{fecha_uid}.csv'
            header = not ruta.exists()
            self.data.to_csv(ruta, mode='a', index=False, header=header)
            logger.info(f'CSV exportado: {ruta}')

    # ── Utilidades ──────────────────────────────────────────────────

    def capturar_pantalla(self, html=False):
        """Guarda screenshot de la pagina actual.

        Parameters
        ----------
        html : bool, default False
            Si True, tambien guarda el page source en un .txt.
        """
        if self.driver:
            nombre    = f'{self.__class__.__name__}_{obtener_fecha_uid()}'
            ruta_png  = SCREENSHOTS_DIR / f'{nombre}.png'
            self.driver.save_screenshot(str(ruta_png))
            logger.debug(f'Screenshot: {ruta_png}')
            if html:
                ruta_txt = SCREENSHOTS_DIR / f'{nombre}.txt'
                ruta_txt.write_text(self.driver.page_source, encoding='utf-8')
                logger.debug(f'HTML guardado: {ruta_txt}')
