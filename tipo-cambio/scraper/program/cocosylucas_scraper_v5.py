"""Extraccion, procesamiento y exportacion de tipos de cambio de Cocos y Lucas."""

import logging
import pandas as pd
from datetime import datetime
from time import sleep, time
from selenium.webdriver.common.by import By
from program.utilidades import obtener_driver, obtener_fecha_uid, obtener_tiempo_transcurrido
from program.models import TipoCambio
from program.helpers import DATA_DIR, SCREENSHOTS_DIR, extractor
from program.lectura_texto import esperar_tc_texto, diagnostico, leer_por_http, registrar_fallo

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
            try:
                self.driver.get(self.url)
            except Exception as e:
                logger.info(f'Cocos y Lucas: la página no terminó de cargar ({type(e).__name__}); se continúa')
                try:
                    self.driver.execute_script("window.stop();")
                except Exception:
                    pass

            def esperar(by, nombre, segundos=20):
                fin = time() + segundos
                while time() < fin:
                    el = self.driver.find_elements(by, nombre)
                    if el:
                        return el
                    sleep(1)
                return []

            # Banner de cookies (puede no aparecer)
            for b in esperar(By.CLASS_NAME, "bcp_btn_aceptar", 6)[:1]:
                try:
                    b.click()
                except Exception:
                    pass
            # DNI de ejemplo para ver la cotización
            campo = esperar(By.NAME, "bcp-input-2", 20)
            if campo:
                try:
                    campo[0].send_keys(87654322)
                    sleep(2)
                    self.driver.find_elements(By.TAG_NAME, "button")[0].click()
                except Exception as e:
                    logger.info(f'Cocos y Lucas: no se pudo ingresar el DNI ({e})')
            else:
                logger.info('Cocos y Lucas: no apareció el campo de DNI; se intenta leer la página igual')

            # 1) Selector de siempre (esperando a que carguen los montos)
            tc_compra = tc_venta = None
            fin = time() + 20
            while time() < fin and tc_compra is None:
                try:
                    v = extractor(self.driver.find_elements(By.NAME, "exchange-rate-type-div-change-sale")[1].text)
                    c = extractor(self.driver.find_elements(By.NAME, "exchange-rate-type-div-change-purchase")[0].text)
                    if 2.5 <= c <= 5 and 2.5 <= v <= 5 and c < v:
                        tc_compra, tc_venta = c, v
                except Exception:
                    sleep(1)
            # 2) Respaldo: leer el texto visible
            if tc_compra is None:
                par = esperar_tc_texto(self.driver, espera=10)
                if not par:
                    diag = diagnostico(self.driver)
                    par, info_http = leer_por_http(self.url)
                if not par:
                    logger.info(f'Cocos y Lucas sin tipo de cambio. {diag} | {info_http}')
                    registrar_fallo('Cocos y Lucas', f'{diag} | {info_http}')
                    self.capturar_pantalla()
                    raise ValueError('No se encontró el tipo de cambio de Cocos y Lucas')
                tc_compra, tc_venta = par
            logger.info(f'Cocos y Lucas: compra={tc_compra} venta={tc_venta}')
            tiempo   = extraccion_inicio.strftime('%d-%m-%y %I:%M %p')
            spread   = f'{(tc_venta - tc_compra):.4f}'
            duracion = obtener_tiempo_transcurrido(extraccion_inicio, datetime.now())
            self.tipo_cambio = TipoCambio(
                tiempo=tiempo, casa=self.nombre,
                tc_compra=tc_compra, tc_venta=tc_venta,
                spread=spread, duracion=duracion
            )
            self.error = False

        except Exception as e:
            self.error = True
            self.tipo_cambio = None
            logger.info(f'Hubo un error al extraer tipo de cambio de Cocos y Lucas: {type(e).__name__}: {str(e)[:200]}')
            from program.lectura_texto import DIAGNOSTICOS
            if 'Cocos y Lucas' not in DIAGNOSTICOS:
                registrar_fallo('Cocos y Lucas', f'{type(e).__name__}: {str(e)[:300]}')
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
