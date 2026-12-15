"""Extraccion, procesamiento y exportacion de tipos de cambio."""

import logging
import pandas as pd
from datetime import datetime
from time import sleep, time
from tqdm import tqdm                          # <-- tqdm estandar (no notebook)
from program.utilidades import obtener_driver, obtener_fecha_uid, obtener_tiempo_transcurrido
from program.models import TipoCambio
from program.helpers import MATRIZ, DATA_DIR, SCREENSHOTS_DIR, extractor
from program.lectura_texto import esperar_tc_texto, diagnostico, leer_por_http, registrar_fallo, FUENTES_API, SIN_RESPALDO_HTTP

logger = logging.getLogger('FIN120_2630_CasasDeCambio')


class CasasScraper:
    """Scraper de casas de cambio online.

    Parameters
    ----------
    headless : bool, default True
        Habilitar modo headless de Selenium.

    Attributes
    ----------
    matriz : pd.DataFrame
        DataFrame de configuracion de casas de cambio.
    tipos_cambio : list[TipoCambio]
        Tipos de cambio extraidos exitosamente.
    casas_error : list[str]
        Casas de cambio que fallaron en la primera pasada.
    data : pd.DataFrame
        Resultado consolidado listo para exportar.
    """

    def __init__(self, headless=True):
        self.headless = headless
        self.matriz = MATRIZ.copy()
        self.driver = None
        self.tipos_cambio = []
        self.casas_error = []
        self.data = pd.DataFrame()

    # ── Flujo principal ─────────────────────────────────────────────

    def ejecutar(self):
        """Ejecuta el proceso completo."""
        self.extraer_datos()
        self.extraer_datos_error()
        self.procesar_datos()
        self.exportar_datos()

    # ── Extraccion ──────────────────────────────────────────────────

    def _extraer_una_casa(self, casa: str) -> TipoCambio:
        """Extrae compra y venta de una casa de cambio.

        Parameters
        ----------
        casa : str
            Nombre de la casa (indice en self.matriz).

        Returns
        -------
        TipoCambio
            Objeto con los datos extraidos.

        Raises
        ------
        Exception
            Cualquier error durante la extraccion.
        """
        extraccion_inicio = datetime.now()
        # 0) Casas con fuente en vivo (la API que usa su propia web): es lo más exacto y rápido
        if casa in FUENTES_API:
            try:
                par = FUENTES_API[casa]()
            except Exception as e:
                par = None
                logger.info(f'[{casa}] API en vivo falló ({type(e).__name__}: {str(e)[:120]}); se usa el navegador')
            if par:
                tc_compra, tc_venta = par
                logger.info(f'[{casa}] compra={tc_compra} venta={tc_venta} (api)')
                return TipoCambio(tiempo=extraccion_inicio.strftime('%d-%m-%y %I:%M %p'), casa=casa,
                                  tc_compra=tc_compra, tc_venta=tc_venta, spread=f'{(tc_venta - tc_compra):.4f}',
                                  duracion=obtener_tiempo_transcurrido(extraccion_inicio, datetime.now()))
        try:
            self.driver.get(self.matriz.loc[casa, 'Link'])
        except Exception as e:
            # La página no terminó de cargar a tiempo (o el navegador falló): se sigue con lo que haya cargado
            logger.info(f'[{casa}] la página no terminó de cargar ({type(e).__name__}); se continúa')
            try:
                self.driver.execute_script("window.stop();")
            except Exception:
                pass

        # 1) Selector HTML de siempre, esperando a que cargue (en vez de una pausa fija)
        tc_compra = tc_venta = None
        con_selector = bool(self.matriz.loc[casa, "Palabra_buy"])
        limite = time() + self.matriz.loc[casa, 'Sleep'] + 8 if con_selector else 0
        while time() < limite:
            try:
                c = float(extractor(self.driver.find_elements(
                    self.matriz.loc[casa, "Tipo_Find"], self.matriz.loc[casa, "Palabra_buy"]
                )[self.matriz.loc[casa, "No_buy"]].text))
                v = float(extractor(self.driver.find_elements(
                    self.matriz.loc[casa, "Tipo_Find"], self.matriz.loc[casa, "Palabra_sell"]
                )[self.matriz.loc[casa, "No_sell"]].text))
                if 2.5 <= c <= 5 and 2.5 <= v <= 5 and c < v and v - c <= 0.25:
                    tc_compra, tc_venta, metodo = c, v, "selector"
                    break
            except Exception:
                pass
            sleep(1)

        # 2) Respaldo: leer el texto visible de la página ("Compra 3.45 / Venta 3.48")
        if tc_compra is None:
            try:
                par = esperar_tc_texto(self.driver, espera=max(15, self.matriz.loc[casa, 'Sleep'] + 10))
            except Exception:
                par = None
            if par:
                tc_compra, tc_venta = par
                metodo = "texto"
            else:
                # 3) Último respaldo: el HTML descargado sin navegador
                try:
                    diag = diagnostico(self.driver)
                except Exception as e:
                    diag = f'navegador sin respuesta ({type(e).__name__})'
                if casa in SIN_RESPALDO_HTTP:
                    par, info_http = None, 'respaldo HTTP desactivado (precio del HTML desactualizado)'
                else:
                    par, info_http = leer_por_http(self.matriz.loc[casa, 'Link'])
                if par:
                    tc_compra, tc_venta = par
                    metodo = "http"
                else:
                    logger.info(f'[{casa}] sin tipo de cambio. {diag} | {info_http}')
                    registrar_fallo(casa, f'{diag} | {info_http}')
                    self.capturar_pantalla()
                    raise ValueError(f'No se encontró el tipo de cambio de {casa}')
        logger.info(f'[{casa}] compra={tc_compra} venta={tc_venta} ({metodo})')

        tiempo   = extraccion_inicio.strftime('%d-%m-%y %I:%M %p')
        spread   = f'{(tc_venta - tc_compra):.4f}'
        duracion = obtener_tiempo_transcurrido(extraccion_inicio, datetime.now())
        return TipoCambio(tiempo=tiempo, casa=casa, tc_compra=tc_compra,
                          tc_venta=tc_venta, spread=spread, duracion=duracion)

    def _ejecutar_pasada(self, casas: list, desc: str) -> tuple[list, list]:
        """Ejecuta una pasada de extraccion sobre una lista de casas.

        Parameters
        ----------
        casas : list[str]
            Lista de casas a procesar.
        desc : str
            Descripcion para la barra de progreso.

        Returns
        -------
        tuple[list[TipoCambio], list[str]]
            Tipos de cambio obtenidos y casas con error.
        """
        inicio = time()
        if self.driver is None:
            self.driver = obtener_driver(headless=self.headless)

        tipos_cambio = []
        casas_error  = []

        try:
            for casa in tqdm(casas, desc=desc):
                try:
                    tc = self._extraer_una_casa(casa)
                    tipos_cambio.append(tc)
                except Exception as e:
                    casas_error.append(casa)
                    from program.lectura_texto import DIAGNOSTICOS
                    if casa not in DIAGNOSTICOS:
                        registrar_fallo(casa, f'{type(e).__name__}: {str(e)[:300]}')
                    logger.info(f'[{casa}] falló: {type(e).__name__}: {str(e)[:200]}')
        except Exception as e:
            logger.debug(f'Excepcion global en pasada [{desc}]: {e}')
            self.capturar_pantalla()
        finally:
            self.driver.quit()
            self.driver = None

        tiempo = obtener_tiempo_transcurrido(inicio, time())
        logger.info(f'[{desc}] OK: {len(tipos_cambio)} | Error: {len(casas_error)} | Tiempo: {tiempo}')
        return tipos_cambio, casas_error

    def extraer_datos(self):
        """Primera pasada: extrae datos de todas las casas."""
        logger.info('Extrayendo datos de casas de cambio...')
        tipos_cambio, casas_error = self._ejecutar_pasada(
            list(self.matriz.index), desc='Casas'
        )
        if tipos_cambio:
            self.tipos_cambio = tipos_cambio
            self.data = pd.DataFrame([tc.model_dump() for tc in tipos_cambio])
        if casas_error:
            self.casas_error = casas_error

    def extraer_datos_error(self):
        """Segunda pasada: reintenta las casas que fallaron."""
        if not self.casas_error:
            return
        logger.info(f'Reintentando {len(self.casas_error)} casas con error...')
        tipos_cambio, casas_error = self._ejecutar_pasada(
            self.casas_error, desc='Reintento'
        )
        if tipos_cambio:
            self.tipos_cambio.extend(tipos_cambio)
            df = pd.DataFrame([tc.model_dump() for tc in tipos_cambio])
            self.data = pd.concat([self.data, df], ignore_index=True)
        self.casas_error = casas_error

    # ── Procesamiento y exportacion ─────────────────────────────────

    def procesar_datos(self):
        """Limpia y normaliza el DataFrame."""
        if not self.data.empty:
            self.data.columns = self.data.columns.str.title()
            self.data = (
                self.data[(self.data['Tc_Compra'] != 0) & (self.data['Tc_Venta'] != 0)]
                .reset_index(drop=True)
            )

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
        """Guarda screenshot (y opcionalmente HTML) de la pagina actual.

        Parameters
        ----------
        html : bool, default False
            Si True, tambien guarda el page source en un .txt.
        """
        if self.driver:
            nombre = f'{self.__class__.__name__}_{obtener_fecha_uid()}'
            ruta_png = SCREENSHOTS_DIR / f'{nombre}.png'
            self.driver.save_screenshot(str(ruta_png))
            logger.debug(f'Screenshot: {ruta_png}')
            if html:
                ruta_txt = SCREENSHOTS_DIR / f'{nombre}.txt'
                ruta_txt.write_text(self.driver.page_source, encoding='utf-8')
                logger.debug(f'HTML guardado: {ruta_txt}')
