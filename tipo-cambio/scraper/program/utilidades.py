"""Funciones comunes que se pueden utilizar en cualquier proyecto de scraping.
"""

import math
import re
import sys
from datetime import date, datetime, timedelta
from logging import Formatter, getLogger, StreamHandler
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
# from seleniumwire import webdriver as webdriverwire
# from selenium.webdriver.chrome.service import Service
# from webdriver_manager.chrome import ChromeDriverManager

USER_AGENT = None  # None = usar el del Chrome instalado (sin 'Headless'); un UA viejo delata al bot
#configuracion=Service(ChromeDriverManager().install())

def obtener_driver(headless=True, imagenes=False, notificaciones=False, user_agent=USER_AGENT, user_data=False, wire=False, wait=0):
    """Obtiene driver de Selenium preconfigurado.
    Parameters
    ----------
    headless : bool, default True
        Habilitar modo headless (background).
    imagenes : bool, default False
        Habilitar carga de imagenes.
    notificaciones : bool, default False
        Habilitar notificaciones.
    user_agent : str, default USER_AGENT
        Configurar un user-agent.
    user_data : bool, default False
        Habilitar carpeta user_data en Chrome.
    wire : bool, default False
        Habilitar uso de Selenium Wire.
    wait : int, default 0
        Tiempo de espera (segundos) implicito de Selenium.
    Returns
    -------
    WebDriver
        Driver de Selenium.
    """
    options = Options()
    if headless:
        # options.add_argument('--headless')
        options.add_argument("--headless=new")
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-extensions')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-infobars')
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_argument('--no-sandbox')
    options.add_argument('--window-size=1920,1080')
    if user_agent:
        options.add_argument(f'user-agent={user_agent}')
    options.add_argument('--lang=es-PE')
    # No esperar anuncios ni trackers: se sigue apenas el HTML está listo (los números se esperan aparte)
    options.page_load_strategy = 'eager'
    # Mantener sesion de navegador
    if user_data:
        ruta_user_data = Path(Path.cwd(), 'data', 'user_data')
        ruta_user_data.mkdir(parents=True, exist_ok=True)
        options.add_argument(f'user-data-dir={str(ruta_user_data)}')
    images = 1 if imagenes else 2
    notifications = 1 if notificaciones else 2
    prefs = {
        'profile.default_content_setting_values': {
            'images': images,
            'notifications': notifications,
        }
    }
    options.add_experimental_option('excludeSwitches', ['enable-automation'])
    options.add_experimental_option('useAutomationExtension', False)
    options.add_experimental_option('prefs', prefs)
    # Utilizar webdriver de Selenium o Selenium Wire
    if wire:
        driver = webdriverwire.Chrome(options=options)
    else:
        driver = webdriver.Chrome(options=options)           #COMENTAREMOS ESTO POR EL MOMENTO
        #driver = webdriver.Chrome(service=ChromeDriverManager().install())      #DESCOMENTAREMOS ESTO SI LA LINEA DE ARRIBA ESTA COMENTADA Y VICEVERSA
    # Implicit wait
    if wait > 0:
        driver.implicitly_wait(wait)
    # Page load timeout
    driver.set_page_load_timeout(45)
    # Parecer un navegador normal: UA real sin "HeadlessChrome" y sin navigator.webdriver
    try:
        if not user_agent:
            ua = driver.execute_script("return navigator.userAgent").replace("HeadlessChrome", "Chrome")
            driver.execute_cdp_cmd("Network.setUserAgentOverride",
                                   {"userAgent": ua, "acceptLanguage": "es-PE,es;q=0.9,en;q=0.8", "platform": "Windows"})
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source":
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
            "Object.defineProperty(navigator,'languages',{get:()=>['es-PE','es','en']});"})
    except Exception:
        pass
    return driver

def obtener_logger(nombre, ruta=None, max_dias=14):
    """Obtiene logger con el nombre establecido.

    Parameters
    ----------
    nombre : str
        Nombre del logger.
    ruta : str or None, default None
        Ruta de carpeta en donde se almacenan los logs.
    max_dias : int, default 14
        Cantidad máxima de días que se almacenan los logs.

    Returns
    -------
    Logger
        Logger con el nombre establecido.
    """
    # Retornar logger si ya existe
    logger = getLogger(nombre)
    if logger.hasHandlers():
        return logger
    # Configurar logger
    logger.setLevel(10)  # DEBUG
    # Logs con salida en pantalla
    stream_handler = StreamHandler(sys.stdout)
    stream_handler.setLevel(20)  # INFO
    stream_format = '%(asctime)s %(levelname)s: %(message)s'
    stream_handler.setFormatter(Formatter(stream_format))
    logger.addHandler(stream_handler)
    # Logs con salida en archivo rotatorio por dia
    ruta_logs = str(Path(Path.cwd(), 'logs', f'{nombre}.log')) if ruta is None else str(Path(ruta, f'{nombre}.log'))
    file_handler = TimedRotatingFileHandler(ruta_logs, when='midnight', backupCount=max_dias, encoding='utf-8')
    file_handler.setLevel(10)  # DEBUG
    file_format = '%(asctime)s %(levelname)s: %(message)s [en %(filename)s:%(funcName)s %(lineno)d]'
    file_handler.setFormatter(Formatter(file_format))
    logger.addHandler(file_handler)
    return logger


def obtener_fecha_uid(hora=True, ms=True):
    """Obtiene texto unico con fecha y hora.

    Parameters
    ----------
    hora : bool, default True
        Habilitar formato con hora.
    ms : bool, default True
        Habilitar formato con milisegundos.

    Returns
    -------
    str
        Cadena de texto unica con fecha y hora.
    """
    if hora is False:
        return datetime.now().strftime("%Y%m%d")
    else:
        if ms:
            return datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        else:
            return datetime.now().strftime("%Y%m%d_%H%M%S")


def obtener_tiempo_transcurrido(inicio, fin):
    """Obtiene tiempo transcurrido entre dos tiempos.

    Parameters
    ----------
    inicio : time.time or datetime.datetime
        Variable de tiempo inicial.
    fin : time.time or datetime.datetime
        Variable de tiempo final.

    Returns
    -------
    str
        Cadena de texto con tiempo transcurrido (ej: 1h 15m 20s).
    """
    diferencia = fin - inicio
    if isinstance(diferencia, timedelta):
        diferencia = diferencia.seconds
    tiempo = str(timedelta(seconds=diferencia))
    tiempo_split = tiempo.split(':')
    horas = int(tiempo_split[0])
    minutos = int(tiempo_split[1])
    segundos = math.floor(float(tiempo_split[2]))
    if horas > 0:
        return f'{horas}h {minutos}m {segundos}s'
    elif minutos > 0:
        return f'{minutos}m {segundos}s'
    else:
        return f'{segundos}s'


def obtener_numero(texto):
    """Obtiene numero de una cadena de texto.

    Parameters
    ----------
    texto : str
        Cadena de texto con numero.

    Returns
    -------
    int
        Numero extraido de cadena de texto.
    """
    filtrar_numero = r"\d+"
    numero = re.search(filtrar_numero, texto)
    if numero is not None:
        return int(numero.group(0))
    else:
        return 0


def obtener_fecha_proximo_mes(fecha):
    """Obtiene la fecha del proximo mes.

    Si el dia del proximo mes no es valido, se condiera el ultimo dia del proximo mes.
    """
    mes = fecha.month + 1
    anio = fecha.year
    if mes == 13:
        mes = 1
        anio = fecha.year + 1
    dia = min(fecha.day, (date(anio, mes + 1, 1) - timedelta(days=1)).day)
    return date(anio, mes, dia)


def obtener_fecha_manana(fecha):
    """Obtiene la fecha de mañana.
    """
    return fecha + timedelta(days=1)


def obtener_rango_fechas(fecha_inicio, fecha_fin, formato='%d/%m/%Y'):
    """Obtiene rango de fechas entre dos fechas.

    Parameters
    ----------
    fecha_inicio : datetime.date
        Fecha inicial
    fecha_fin : datetime.date
        Fecha final.
    formato : str, default `%d/%m/%Y`
        Formato de fechas de retorno.

    Returns
    -------
    list[str]
        Lista de fechas en formato especificado.
    """
    rango_fechas = []
    if fecha_inicio <= fecha_fin:
        for dias in range((fecha_fin - fecha_inicio).days + 1):
            fecha = fecha_inicio + timedelta(days=dias)
            rango_fechas.append(fecha.strftime(formato))
    return rango_fechas
