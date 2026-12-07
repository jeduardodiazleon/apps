"""Extraccion, procesamiento y exportacion de tipos de cambio de BBVA T-Cambio.

v6 — Refactor: rutas absolutas via pathlib, sin dependencia del working directory.
"""

import logging
import pandas as pd
from datetime import datetime
from time import sleep, time

from selenium.webdriver.common.by import By
from program.utilidades import obtener_driver, obtener_fecha_uid, obtener_tiempo_transcurrido
from program.models import TipoCambio
from program.helpers import DATA_DIR, SCREENSHOTS_DIR, extractor

logger = logging.getLogger('FIN120_2630_CasasDeCambio')


# ── Fragmento JS reutilizable: navegacion por Shadow DOM ────────────────────

_JS_BASE = """
function getTcambioShadow() {
    var host1 = document.getElementById('cells-template-cotizador-tcambio');
    if (!host1 || !host1.shadowRoot) return null;
    var template = host1.shadowRoot.querySelector(
        'cells-template-openmarket-pe-splash-form-template'
    ) || host1.shadowRoot.getElementById('cellsTemplateOpenmarketPeSplashFormTemplate');
    if (!template) return null;
    var tcambio = template.querySelector('#cellsTcambioZpBnetComponent');
    if (!tcambio || !tcambio.shadowRoot) return null;
    return tcambio.shadowRoot;
}
function getQuoterShadow() {
    var sr = getTcambioShadow();
    if (!sr) return null;
    var q = sr.querySelector('#cellsQuoterTcambioZpBnet');
    return (q && q.shadowRoot) ? q.shadowRoot : null;
}
"""

JS_GET_QUOTER_ROOT = _JS_BASE + "return getQuoterShadow();"

JS_GET_INPUT_DNI = _JS_BASE + """
var qsr = getQuoterShadow();
if (!qsr) return null;
var wrapper = qsr.querySelector('#documentNumberInput');
if (!wrapper || !wrapper.shadowRoot) return null;
function findInput(node) {
    if (!node) return null;
    var inp = node.querySelector('input');
    if (inp) return inp;
    var children = node.querySelectorAll('*');
    for (var i = 0; i < children.length; i++) {
        if (children[i].shadowRoot) {
            inp = findInput(children[i].shadowRoot);
            if (inp) return inp;
        }
    }
    return null;
}
return findInput(wrapper.shadowRoot);
"""

JS_GET_DNI_WRAPPER = _JS_BASE + """
var qsr = getQuoterShadow();
if (!qsr) return null;
return qsr.querySelector('#documentNumberInput');
"""

JS_GET_INPUT_MONTO = _JS_BASE + """
var qsr = getQuoterShadow();
if (!qsr) return null;
var wrapper = qsr.querySelector('#BbvaWebFormAmount');
if (!wrapper || !wrapper.shadowRoot) return null;
function findInput(node) {
    if (!node) return null;
    var inp = node.querySelector('input');
    if (inp) return inp;
    var children = node.querySelectorAll('*');
    for (var i = 0; i < children.length; i++) {
        if (children[i].shadowRoot) {
            inp = findInput(children[i].shadowRoot);
            if (inp) return inp;
        }
    }
    return null;
}
return findInput(wrapper.shadowRoot);
"""

JS_GET_MONTO_WRAPPER = _JS_BASE + """
var qsr = getQuoterShadow();
if (!qsr) return null;
return qsr.querySelector('#BbvaWebFormAmount');
"""

JS_GET_COTIZAR_BUTTON = _JS_BASE + """
var qsr = getQuoterShadow();
if (!qsr) return null;
return qsr.querySelector('#bbvaButtonDefaultCotizar');
"""

JS_GET_VENDO_OPTION = _JS_BASE + """
var qsr = getQuoterShadow();
if (!qsr) return null;
var rg = qsr.querySelector('#optionOperationType');
if (!rg || !rg.shadowRoot) return null;
var radios = rg.shadowRoot.querySelectorAll('bbva-form-radio-button-input');
return (radios.length >= 2) ? radios[1] : null;
"""

JS_GET_TC_EXCHANGE_RATE = _JS_BASE + """
var sr = getTcambioShadow();
if (!sr) return null;
var summary = sr.querySelector('#cellsSummaryTcambioZpBnet');
if (!summary || !summary.shadowRoot) return null;
var ssr = summary.shadowRoot;

function getText(el) {
    if (!el) return '';
    var t = el.innerText;
    if (t && t.trim()) return t.trim();
    t = el.textContent;
    if (t && t.trim()) return t.trim();
    if (el.shadowRoot) {
        t = el.shadowRoot.innerText || el.shadowRoot.textContent;
        if (t && t.trim()) return t.trim();
    }
    return '';
}

var tcEl = ssr.querySelector('#bbvaTypeTextExchangeRate');
var tcText = getText(tcEl);
if (tcText && /\\d/.test(tcText)) return tcText;

var fullText = summary.innerText;
if (fullText && fullText.trim()) return fullText.trim();
return ssr.textContent;
"""

JS_CHECK_SUMMARY_HAS_TC = _JS_BASE + """
var sr = getTcambioShadow();
if (!sr) return false;
var summary = sr.querySelector('#cellsSummaryTcambioZpBnet');
if (!summary || !summary.shadowRoot) return false;
var text = summary.innerText || '';
if (/tipo de cambio/i.test(text) && /\\d+\\.\\d+/.test(text)) return true;
var tcEl = summary.shadowRoot.querySelector('#bbvaTypeTextExchangeRate');
if (tcEl) {
    var t = tcEl.innerText || tcEl.textContent || '';
    if (tcEl.shadowRoot) t = t || tcEl.shadowRoot.textContent || '';
    if (/\\d/.test(t)) return true;
}
return false;
"""

JS_DEBUG_FORM_STATE = _JS_BASE + """
var qsr = getQuoterShadow();
if (!qsr) return '{"error":"quoter not found"}';
var r = {};
var dw = qsr.querySelector('#documentNumberInput');
r.dni_wrapper_value = dw ? (dw.value !== undefined ? dw.value : 'no .value') : 'not found';
r.dni_wrapper_tag   = dw ? dw.tagName : 'n/a';
if (dw && dw.shadowRoot) {
    var di = dw.shadowRoot.querySelector('input');
    if (!di) {
        var ft = dw.shadowRoot.querySelector('bbva-form-text');
        if (ft) di = ft.querySelector('input') || (ft.shadowRoot ? ft.shadowRoot.querySelector('input') : null);
    }
    r.dni_input_value = di ? di.value : 'input not found';
} else {
    r.dni_input_value = 'no shadowRoot';
}
var mw = qsr.querySelector('#BbvaWebFormAmount');
r.monto_wrapper_value = mw ? (mw.value !== undefined ? mw.value : 'no .value') : 'not found';
if (mw && mw.shadowRoot) {
    var mi = mw.shadowRoot.querySelector('input');
    if (!mi) {
        var fa = mw.shadowRoot.querySelector('bbva-form-amount');
        if (fa) mi = fa.querySelector('input') || (fa.shadowRoot ? fa.shadowRoot.querySelector('input') : null);
    }
    r.monto_input_value = mi ? mi.value : 'input not found';
} else {
    r.monto_input_value = 'no shadowRoot';
}
var btn = qsr.querySelector('#bbvaButtonDefaultCotizar');
r.btn_disabled = btn ? btn.hasAttribute('disabled') : 'not found';
r.btn_active   = btn ? btn.hasAttribute('active')   : 'n/a';
var sr2 = getTcambioShadow();
var sum = sr2 ? sr2.querySelector('#cellsSummaryTcambioZpBnet') : null;
r.summary_exists = !!sum;
if (sum && sum.shadowRoot) {
    var tcEl2 = sum.shadowRoot.querySelector('#bbvaTypeTextExchangeRate');
    r.tc_textContent   = tcEl2 ? tcEl2.textContent.trim().substring(0, 80)        : 'element not found';
    r.tc_innerText     = tcEl2 ? (tcEl2.innerText || '').trim().substring(0, 80)  : 'n/a';
    r.summary_innerText = (sum.innerText || '').trim().substring(0, 150);
    r.summary_visible  = window.getComputedStyle(sum).display !== 'none';
} else {
    r.tc_textContent = 'no summary shadowRoot';
}
return JSON.stringify(r);
"""


class BBVATCambioScraper:
    """Scraper de tipos de cambio de BBVA T-Cambio."""

    def __init__(self, headless=True):
        self.headless    = headless
        self.nombre      = 'BBVA T-Cambio'
        self.url         = 'https://tcambio.bbva.pe/'
        self.driver      = None
        self.tipo_cambio = None
        self.error       = False
        self.data        = pd.DataFrame()

    # ── Flujo principal ─────────────────────────────────────────────

    def ejecutar(self):
        """Ejecuta el proceso completo."""
        self.extraer_datos()
        if self.error:
            logger.info('Reintentando BBVA T-Cambio...')
            self.extraer_datos()
        self.procesar_datos()
        self.exportar_datos()

    # ── Helpers JS ──────────────────────────────────────────────────

    def _wait_for(self, js_script, timeout=20, poll=0.5):
        """Ejecuta JS repetidamente hasta obtener un valor truthy."""
        deadline = time() + timeout
        last_err = None
        while time() < deadline:
            try:
                result = self.driver.execute_script(js_script)
                if result is not None and result is not False:
                    return result
            except Exception as e:
                last_err = e
            sleep(poll)
        raise TimeoutError(
            f"Elemento no encontrado tras {timeout}s. Ultimo error: {last_err}"
        )

    def _js_click(self, element):
        self.driver.execute_script("arguments[0].click()", element)

    def _type_into_bbva_input(self, native_input, wrapper, value):
        """Ingresa un valor en un componente BBVA usando multiples estrategias.

        1. send_keys nativo de Selenium.
        2. Setear .value en el wrapper del componente BBVA.
        3. Dispatch de eventos input/change/blur.
        """
        value = str(value)
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block:'center'}); arguments[0].focus();",
            native_input
        )
        sleep(0.3)
        native_input.clear()
        sleep(0.2)
        native_input.send_keys(value)
        sleep(0.5)
        logger.debug(f'  send_keys result: {native_input.get_attribute("value")!r}')

        if wrapper:
            try:
                self.driver.execute_script("""
                    var w = arguments[0], v = arguments[1];
                    if (w.value !== undefined)      w.value      = v;
                    if (w._value !== undefined)     w._value     = v;
                    if (w.inputValue !== undefined) w.inputValue = v;
                    w.dispatchEvent(new Event('input',  {bubbles:true, composed:true}));
                    w.dispatchEvent(new Event('change', {bubbles:true, composed:true}));
                """, wrapper, value)
            except Exception as e:
                logger.debug(f'  Wrapper value set (no critico): {e}')

        self.driver.execute_script("""
            var el = arguments[0];
            el.dispatchEvent(new Event('input',  {bubbles:true, composed:true}));
            el.dispatchEvent(new Event('change', {bubbles:true, composed:true}));
            el.dispatchEvent(new Event('blur',   {bubbles:true, composed:true}));
        """, native_input)
        sleep(0.3)

    # ── Extraccion principal ─────────────────────────────────────────

    def extraer_datos(self):
        """Extrae TC compra y venta de BBVA T-Cambio."""
        inicio = time()
        if self.driver is None:
            self.driver = obtener_driver(headless=self.headless)
        logger.info('Extrayendo datos de BBVA T-Cambio...')

        try:
            extraccion_inicio = datetime.now()
            self.driver.get(self.url)

            # 1. Esperar Shadow DOM
            logger.debug('Esperando Shadow DOM del quoter...')
            self._wait_for(JS_GET_QUOTER_ROOT, timeout=20)
            logger.debug('Quoter encontrado.')
            sleep(1)

            # 2. DNI
            logger.debug('Ingresando DNI...')
            input_dni   = self._wait_for(JS_GET_INPUT_DNI)
            wrapper_dni = self.driver.execute_script(JS_GET_DNI_WRAPPER)
            self._type_into_bbva_input(input_dni, wrapper_dni, 87654321)
            sleep(2)

            # 3. Monto
            logger.debug('Ingresando monto...')
            input_monto   = self._wait_for(JS_GET_INPUT_MONTO)
            wrapper_monto = self.driver.execute_script(JS_GET_MONTO_WRAPPER)
            self._type_into_bbva_input(input_monto, wrapper_monto, 1000)
            sleep(2)

            logger.debug(f'Pre-cotizar: {self.driver.execute_script(JS_DEBUG_FORM_STATE)}')

            # 4. Cotizar (Compro → TC Venta)
            logger.debug('Click Cotizar (Compro)...')
            self._js_click(self._wait_for(JS_GET_COTIZAR_BUTTON))
            sleep(5)
            logger.debug(f'Post-cotizar: {self.driver.execute_script(JS_DEBUG_FORM_STATE)}')
            self.capturar_pantalla()

            logger.debug('Esperando TC Venta...')
            self._wait_for(JS_CHECK_SUMMARY_HAS_TC, timeout=15)
            tc_text = self.driver.execute_script(JS_GET_TC_EXCHANGE_RATE)
            if not tc_text or not tc_text.strip():
                raise ValueError("TC vacio (Compro)")
            tc_venta = extractor(tc_text)
            logger.debug(f'TC Venta: {tc_text!r} → {tc_venta}')

            # 5. Cambiar a Vendo → TC Compra
            logger.debug('Cambiando a Vendo...')
            self._js_click(self._wait_for(JS_GET_VENDO_OPTION))
            sleep(2)
            self._js_click(self._wait_for(JS_GET_COTIZAR_BUTTON))
            sleep(5)

            logger.debug('Esperando TC Compra...')
            self._wait_for(JS_CHECK_SUMMARY_HAS_TC, timeout=15)
            tc_text = self.driver.execute_script(JS_GET_TC_EXCHANGE_RATE)
            if not tc_text or not tc_text.strip():
                raise ValueError("TC vacio (Vendo)")
            tc_compra = extractor(tc_text)
            logger.debug(f'TC Compra: {tc_text!r} → {tc_compra}')

            # 6. Guardar resultado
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
            logger.info(f'Error al extraer BBVA T-Cambio: {e}')
            self.capturar_pantalla(html=True)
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
            nombre   = f'{self.__class__.__name__}_{obtener_fecha_uid()}'
            ruta_png = SCREENSHOTS_DIR / f'{nombre}.png'
            self.driver.save_screenshot(str(ruta_png))
            logger.debug(f'Screenshot: {ruta_png}')
            if html:
                ruta_txt = SCREENSHOTS_DIR / f'{nombre}.txt'
                ruta_txt.write_text(self.driver.page_source, encoding='utf-8')
                logger.debug(f'HTML guardado: {ruta_txt}')
