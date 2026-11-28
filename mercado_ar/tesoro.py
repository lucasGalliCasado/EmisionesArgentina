"""Instrumentos del Tesoro: VN en circulación por ticker.

Fuentes (todas NO oficiales para scraping: pueden cambiar sin aviso). Nada se guarda en disco:
  1. Excel de "Colocaciones de deuda" (argentina.gob.ar): todo lo emitido y lo dado de baja en canjes, leído en memoria.
  2. Noticias de resultados de licitación y de conversión (Secretaría de Finanzas): lo posterior al corte del Excel,
     y el 'VNO Total en Circulación' publicado, que sirve de control.

Todo se lleva a un libro de movimientos (`movimientos()`): una fila por alta, baja o licitación, con su fecha de
liquidación. La circulación de un instrumento a una fecha es la suma de los movimientos hasta esa fecha:
circulacion = emitido + otras operaciones - dado de baja en canjes + cambios posteriores al corte del Excel.
Es exacta solo para instrumentos que amortizan íntegramente al vencimiento (columna `amortiza_al_vencimiento`).
Los canjes posteriores al corte que no vengan en una noticia de conversión no se pueden incorporar."""
import re
import unicodedata
import warnings
import zipfile
from datetime import date
from io import BytesIO, StringIO
from typing import Any
from urllib.parse import urljoin
import pandas as pd
from bs4 import BeautifulSoup
from . import mecon
from ._util import get_html, get_bytes, fechas_en, fechas_a_guiones
from . import tickers
from .tickers import clave_nombre

#Página del MECON con los links a los Excel de colocaciones
INDICE = "https://www.argentina.gob.ar/economia/finanzas/deudapublica/colocacionesdedeuda"

#Nombres de los meses, en orden, para pasar 'marzo' -> 3
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]

#Ticker entre paréntesis seguido de un guion: '(S29E7 - ...' o '(S29E7 – ...' (guion largo).
#En las conversiones puede venir detrás de la opción: '(OPCION 1 - TZV28 – reapertura)'
TICKER = re.compile(r"\(\s*(?:OPCI[OÓ]N\s*\d+\s*[-–]\s*)?([A-Z0-9]{4,6})\s*[-–]")

#Ticker suelto dentro de un texto (4 a 6 caracteres con al menos una letra y un número):
#'VNO a Rescatar del TZV26', 'VNO DEL TZX26 A INTEGRAR', '... suscriptos con LELINK D30O6'
TICKER_SUELTO = re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{4,6}\b")

#circulacion_por_ticker no devuelve los instrumentos que vencieron antes de esta fecha (salvo vencimiento_desde=None)
VENCIMIENTO_MINIMO = date(2025, 1, 1)

#Columnas del libro de movimientos (ver `movimientos`)
COLS_MOV = ["fecha_liquidacion", "clave", "ticker", "concepto", "delta_mm", "fuente", "url"]

#Columnas de parsear_conversion (descripcion: la del instrumento nuevo; vacía en la fila del instrumento rescatado)
COLS_CONV = ["ticker", "delta_mm", "fecha", "url", "descripcion"]

#Instrumentos que aparecen en las noticias (ver movimientos_noticias): para los que todavía no están en el Excel
COLS_INSTR_NOTICIAS = ["ticker", "instrumento", "vencimiento", "moneda_origen"]

#Fecha de vencimiento escrita en texto: 'VENCIMIENTO 29 DE ENERO DE 2027' (a veces sin el último 'DE': '31 DE MARZO 2028')
VENCIMIENTO = re.compile(r"VENCIMIENTO\s+(\d{1,2})\s+DE\s+(\w+)\s+(?:DE\s+)?(\d{4})", re.I)

#Celda con un valor de las tablas de las noticias: '$ 4.976.326', 'USD 425', '27,47%', '2,25% (**)', '-' o vacía.
#Lo que no tiene esta forma es texto (por ejemplo, la descripción partida en dos celdas)
ES_VALOR = re.compile(r"^\s*(?:[-–]\s*$|(?:\$|USD|U\$S)?\s*-?\s*[\d.,]*\d)", re.I)

#Fecha en el nombre de los archivos del Tesoro: dd-mm-aaaa o dd_mm_aa (así las publica al momento de escribir esto)
FECHA_ARCHIVO = re.compile(r"(\d{2})[-_](\d{2})[-_](\d{4}|\d{2})(?!\d)")

#Nombre de hoja (solo letras, minúsculas) -> qué representa. Las tres últimas son del formato 2020.
HOJAS = {"bonos": "colocacion", "letras": "colocacion", "letrasisp": "isp", "canjesconversiones": "canje",
         "otrasoperaciones": "otras", "colocaciones": "colocacion", "otrascolocaciones": "otras",
         "canje": "colocacion"}


def _norm(texto) -> str:
    """Minúsculas, sin acentos y con los espacios colapsados ('Instrumento  a dar de baja' -> '... a dar ...')."""
    #Separamos cada letra de su acento ('á' -> 'a' + '´')
    t = unicodedata.normalize("NFKD", str(texto))

    #Pasamos a ASCII descartando lo que no entra (los acentos sueltos)
    t = t.encode("ascii", "ignore").decode()

    #Reemplazamos cualquier tira de espacios (o tabs, saltos de línea) por un único espacio
    t = re.sub(r"\s+", " ", t)

    #Sacamos los espacios de los extremos y pasamos todo a minúsculas
    return t.strip().lower()


def _anio4(anio) -> int:
    """Año con 4 dígitos: '27' -> 2027, '2027' -> 2027 (los Excel y los nombres mezclan los dos formatos)."""
    #Pasamos el año a entero
    anio = int(anio)
    #Si vino con 2 dígitos le sumamos 2000
    if anio < 100:
        anio = anio + 2000
    return anio


def buscar_columna(encabezados, clave) -> int | None:
    """Índice de la primera columna cuyo encabezado (normalizado con _norm) contiene 'clave', o None si no hay.
    Sirve tanto para los bloques del Excel como para las tablas de las noticias."""
    #Recorremos los encabezados y devolvemos el índice del primero que contenga la clave
    for j, encabezado in enumerate(encabezados):
        if clave in _norm(encabezado):
            return j
    #Si ninguno la contiene, no hay columna
    return None


def valor(fila, j) -> Any:
    """Contenido de la posición j de una fila (Series), o None si la columna no existe (j es None o la fila es más corta)."""
    #Si la columna no existe en esta fila devolvemos None
    if j is None or j >= len(fila):
        return None
    return fila.iloc[j]


def _concat(partes, columnas=None) -> pd.DataFrame:
    """Junta los DataFrames no vacíos; si no queda ninguno devuelve uno vacío (con esas columnas)."""
    #Nos quedamos solo con los DataFrames que tienen filas
    partes = [p for p in partes if not p.empty]
    #Si quedó alguno los juntamos; si no, devolvemos uno vacío con las columnas pedidas
    if partes:
        return pd.concat(partes, ignore_index=True)
    return pd.DataFrame(columns=columnas)


def a_numero(texto) -> float:
    """'$ 4.976.326' -> 4976326.0 · '1.041,92' -> 1041.92 · '27,47%' -> 0.2747 · '-' o None -> nan"""
    #Si no hay texto no hay número
    if texto is None:
        return float("nan")

    #Sacamos las notas al pie: (*) (**)
    t = re.sub(r"\(\*+\)", "", str(texto))

    #Nos fijamos si es un porcentaje antes de borrar el '%'
    es_porcentaje = "%" in t

    #Nos quedamos solo con dígitos, comas, puntos y el signo menos (saca $, USD, espacios, %)
    t = re.sub(r"[^\d,.\-]", "", t)

    #Si no quedó nada (o solo un guion) no hay número
    if t in ("", "-"):
        return float("nan")

    #Formato argentino: el punto separa miles y la coma los decimales
    t = t.replace(".", "")
    t = t.replace(",", ".")
    valor = float(t)

    #Si era porcentaje lo pasamos a proporción (27,47% -> 0.2747)
    if es_porcentaje:
        return valor / 100
    return valor


# ---------------------------------------------------------------- noticias (resultados y conversiones)

def _tablas(html) -> list[pd.DataFrame]:
    """Tablas de la noticia (solo las del <article>). Lista vacía si no hay."""
    #Hacemos la sopa y buscamos el <article>, que es donde está el cuerpo de la noticia
    soup = BeautifulSoup(html, "html.parser")
    articulo = soup.find("article")

    #Si hay <article> leemos solo eso; si no, la página entera
    if articulo:
        fuente = str(articulo)
    else:
        fuente = html

    #pd.read_html devuelve una lista de DataFrames (uno por <table>) y tira ValueError si no hay ninguna
    try:
        return pd.read_html(StringIO(fuente))
    except ValueError:
        return []


def _vencimiento_en_texto(descripcion) -> date | None:
    """'... VENCIMIENTO 29 DE ENERO DE 2027 ...' -> date(2027, 1, 29), o None si no está."""
    #Buscamos la frase 'VENCIMIENTO dd DE mes DE aaaa'
    v = VENCIMIENTO.search(descripcion)
    #Si no está, o el mes no es un mes válido, no hay vencimiento
    if not v or v[2].lower() not in MESES:
        return None
    #Armamos la fecha pasando el nombre del mes a número
    return date(int(v[3]), MESES.index(v[2].lower()) + 1, int(v[1]))


def _ticker_derivado(descripcion) -> str | None:
    """Ticker armado con las reglas de tickers.py a partir de la descripción larga de la noticia, para los
    instrumentos nuevos que la noticia publica sin ticker. None si no hay vencimiento o la regla no alcanza.
    'LETRA DEL TESORO NACIONAL EN PESOS A TASA TAMAR CON VENCIMIENTO 30 DE ABRIL DE 2027' -> 'LETRA/$/tamar/30-04-2027' -> 'M30A7'"""
    #Sin vencimiento no podemos armar el ticker
    venc = _vencimiento_en_texto(descripcion)
    if venc is None:
        return None
    texto = _norm(descripcion)

    #Lo que describe al instrumento: entre 'tesoro nacional' y 'vencimiento' (sin la fecha ni el paréntesis)
    cuerpo = texto.split("vencimiento")[0]
    cuerpo = cuerpo.split("tesoro nacional")[-1].replace("/", " ")

    #Tipo, moneda e indexadores con las palabras que espera tickers.py ('le...' para letras, 'dual', 'link')
    tipo = "letra" if texto.startswith("letra") else "bono"
    if "dual" in cuerpo:
        tipo += " dual"
    #Dollar linked: 'vinculado al dólar', o en dólares sin cupón (como en tickers.py: los bonos en dólares
    #'cero cupón' son dollar linked, TZV27; los hard dollar tienen cupón, AO27 6%)
    if "vinculad" in cuerpo or ("dolares" in cuerpo and "cero cupon" in cuerpo and "%" not in cuerpo):
        cuerpo += " link"
    if "dolares" in cuerpo and "link" not in cuerpo:
        moneda = "u$s"
    else:
        moneda = "$"

    #Armamos un nombre con el formato de los Excel y le pedimos el ticker a tickers.py
    nombre = f"{tipo}/{moneda}/{cuerpo}/{venc:%d-%m-%Y}"
    return tickers.ticker(nombre)


def ticker_en_descripcion(descripcion) -> tuple[str | None, str | None]:
    """(ticker, origen) de un instrumento de una noticia. origen es:
      - 'noticia': la noticia trae el ticker ('(S29E7 - reapertura)', '(nuevo - S17L6)', '(OPCIÓN 2 - TZXM8 - nuevo)');
      - 'derivado': la noticia no lo trae ('(nueva)') y se arma con las reglas de tickers.py (ver _ticker_derivado);
      - None: no se pudo determinar (ticker None)."""
    texto = str(descripcion)

    #Forma habitual: '(TICKER - ...'
    m = TICKER.search(texto)
    if m:
        return m[1], "noticia"

    #Ticker suelto dentro de los paréntesis: '(nuevo - S17L6)', '(nuevo – TZXS7)'
    for parentesis in re.findall(r"\(([^)]*)\)", texto):
        sueltos = [t for t in TICKER_SUELTO.findall(parentesis.upper()) if not t.startswith("OPCI")]
        if sueltos:
            return sueltos[0], "noticia"

    #Si la noticia no trae el ticker, lo armamos a partir de la descripción
    derivado = _ticker_derivado(texto)
    if derivado:
        return derivado, "derivado"
    return None, None


def _celdas(fila) -> list:
    """Celdas de una fila de las tablas de las noticias, corrigiendo dos defectos de armado vistos en las noticias:
      - la descripción partida en dos celdas ('... VENCIMIENTO 15 DE DICIEMBRE' | 'DE 2028 (TXMD8 – reapertura)'):
        se juntan en la primera y los valores se corren a la izquierda;
      - dos valores en una celda separados por '|' ('4,00% | $ 2.434.341'): se separan."""
    #Pasamos las celdas vacías (NaN) a None
    celdas = [None if pd.isna(c) else c for c in fila.tolist()]
    descripcion = "" if celdas[0] is None else str(celdas[0])

    #Juntamos en la descripción las celdas de texto que le siguen
    resto = celdas[1:]
    while resto and resto[0] is not None and not ES_VALOR.match(str(resto[0])):
        descripcion += " " + str(resto.pop(0))

    #Separamos las celdas con dos valores
    valores = []
    for c in resto:
        if c is not None and "|" in str(c):
            valores.extend(p.strip() for p in str(c).split("|"))
        else:
            valores.append(c)

    return [descripcion.strip()] + valores


def _encabezados(tabla) -> list[str]:
    """Encabezados de una tabla de noticia. Si el encabezado quedó partido y parte cayó en una fila de datos sin
    descripción (fila con la primera celda vacía y textos en las otras, ej. 'VNO Total en Circulación'), esos
    textos se agregan al final de los encabezados."""
    #Arrancamos con los encabezados que detectó pandas
    cols = [str(c) for c in tabla.columns]
    #Las filas sin descripción que traen textos son pedazos del encabezado: los agregamos al final
    for _, r in tabla.iterrows():
        if pd.isna(r.iloc[0]):
            cols += [str(c) for c in r.iloc[1:] if pd.notna(c) and not ES_VALOR.match(str(c))]
    return cols


def parsear_resultado(html, fecha, url) -> pd.DataFrame:
    """Filas de las tablas de licitación de una noticia: las que tienen columna 'VNO Total en Circulación'.
    Las demás tablas (resumen, conversiones, precios) se ignoran, así que sirve también para noticias mixtas
    ('Resultado de la licitación por efectivo ... y de la conversión de TZX26').
    No descarta instrumentos: si no se puede determinar el ticker la fila queda con ticker None (con un aviso).
    La columna ticker_origen dice de dónde salió el ticker ('noticia' o 'derivado', ver ticker_en_descripcion)."""
    #Lista donde vamos juntando un diccionario por cada instrumento licitado
    filas = []

    for tabla in _tablas(html):
        cols = _encabezados(tabla)

        #Sin columna de circulación no es una tabla de licitación
        c_circ = buscar_columna(cols, "circulacion")
        if c_circ is None:
            continue

        #Posición de cada dato que buscamos (None si la tabla no lo tiene)
        c_ofertado = buscar_columna(cols, "vno ofertado")
        c_adjudicado = buscar_columna(cols, "vno adjudicado")
        c_efectivo = buscar_columna(cols, "valor efectivo")
        c_precio = buscar_columna(cols, "precio de corte")
        c_tirea = buscar_columna(cols, "tirea")

        for _, fila in tabla.iterrows():
            #Celdas corregidas (ver _celdas). La primera tiene la descripción; su encabezado es el grupo (ej. 'LECAPs')
            r = pd.Series(_celdas(fila))
            descripcion = r.iloc[0]

            #Es un instrumento si nombra un vencimiento o trae ticker, o si tiene VNO adjudicado y no es un total.
            #Lo demás son subtítulos, totales y encabezados partidos
            adjudicado = a_numero(valor(r, c_adjudicado))
            es_instrumento = ("VENCIMIENTO" in descripcion.upper() or TICKER.search(descripcion)
                              or (descripcion and pd.notna(adjudicado) and "total" not in _norm(descripcion)))
            if not es_instrumento:
                continue

            #Buscamos el ticker; si no aparece, avisamos pero no descartamos la fila
            ticker, origen = ticker_en_descripcion(descripcion)
            if ticker is None:
                warnings.warn(f"{url}: no se pudo determinar el ticker, la fila queda con ticker vacío: {descripcion[:100]!r}")

            #Moneda: si la circulación viene en 'USD ...' es dólar; si no, pesos
            circulacion = valor(r, c_circ)
            if str(circulacion).strip().startswith("USD"):
                moneda = "USD"
            else:
                moneda = "ARS"

            #Armamos la fila del instrumento y la agregamos a la lista
            filas.append({
                "ticker": ticker,
                "ticker_origen": origen,
                "descripcion": descripcion,
                "grupo": cols[0],
                "fecha": fecha,
                "vencimiento": _vencimiento_en_texto(descripcion),
                "moneda": moneda,
                "vno_ofertado": a_numero(valor(r, c_ofertado)),
                "vno_adjudicado": a_numero(valor(r, c_adjudicado)),
                "ve_adjudicado": a_numero(valor(r, c_efectivo)),
                "precio_corte": a_numero(valor(r, c_precio)),
                "tirea": a_numero(valor(r, c_tirea)),
                "vn_circulacion": a_numero(circulacion),
                "url": url,
            })

    #Una fila por instrumento licitado
    return pd.DataFrame(filas)


def parsear_conversion(html, fecha, url) -> pd.DataFrame:
    """Tablas de conversión de una noticia (sola o mezclada con una licitación por efectivo).
    Devuelve ticker, delta_mm, fecha, url: cada instrumento nuevo suma su 'VNO Adjudicado' y el convertido resta lo rescatado.

    Una tabla es de conversión si tiene 'VNO Adjudicado' y no tiene 'VNO Total en Circulación'. Formatos vistos:
      - la columna de rescate se llama 'VNO a ser rescatado de la LELINK D30N6', 'VNO a Rescatar del TZV26'
        o 'VNO DEL TZX26 A INTEGRAR POR LOS OFERENTES': de ahí sale el ticker convertido
        (si no, del encabezado de la primera columna: 'CONVERSIÓN TZX26 - ...', '... suscriptos con LELINK D30S6');
      - lo rescatado viene en una fila 'VNO RESCATADO TOTAL' (D30O6) o solo fila por fila (D31G6, D30N6):
        si hay total se usa ese, si no se suman las filas."""
    #Lista donde vamos juntando un diccionario por cada cambio de circulación
    filas = []

    for tabla in _tablas(html):
        cols = _encabezados(tabla)

        #Las tablas de licitación (con circulación) las lee parsear_resultado
        c_adj = buscar_columna(cols, "adjudicado")
        if c_adj is None or buscar_columna(cols, "circulacion") is not None:
            continue

        #Columna con lo rescatado del instrumento convertido
        c_resc = buscar_columna(cols, "rescat")
        if c_resc is None:
            c_resc = buscar_columna(cols, "a integrar")

        #Ticker del instrumento convertido: en el encabezado de la columna de rescate o en el de la primera columna
        candidatos = []
        if c_resc is not None:
            candidatos = TICKER_SUELTO.findall(str(cols[c_resc]))
        if not candidatos:
            candidatos = TICKER_SUELTO.findall(str(cols[0]))
        if not candidatos:
            warnings.warn(f"{url}: tabla con 'VNO Adjudicado' sin columna de circulación ni ticker convertido "
                          f"(¿encabezado mal armado?), se saltea: {str(cols[0])[:60]!r}")
            continue
        viejo = candidatos[-1]

        #Si hay fila de total usamos ese número; si no, sumamos lo rescatado fila por fila
        total = None
        suma_filas = 0.0

        for _, fila in tabla.iterrows():
            r = pd.Series(_celdas(fila))
            desc = r.iloc[0]

            #Fila de total: nos guardamos lo rescatado y pasamos a la siguiente
            if "RESCATADO TOTAL" in desc.upper():
                total = a_numero(valor(r, c_resc))
                continue

            #Sin VNO adjudicado no es un instrumento (filas vacías, subtítulos)
            adjudicado = a_numero(valor(r, c_adj))
            if pd.isna(adjudicado):
                continue

            #Vamos sumando lo rescatado fila por fila, por si no hay fila de total
            rescatado = a_numero(valor(r, c_resc))
            if pd.notna(rescatado):
                suma_filas += rescatado

            #Instrumento nuevo: suma lo adjudicado (con el ticker de la noticia o, si no lo trae, el derivado)
            nuevo, _ = ticker_en_descripcion(desc)
            if nuevo:
                filas.append({"ticker": nuevo, "delta_mm": adjudicado, "fecha": fecha, "url": url, "descripcion": desc})
            else:
                warnings.warn(f"{url}: instrumento nuevo sin ticker en la noticia, no se suma su alta: {desc[:100]!r}")

        #El instrumento convertido pierde lo rescatado
        if c_resc is None:
            warnings.warn(f"{url}: la conversión de {viejo} no informa lo rescatado: no se le descuenta nada")
        else:
            if total is None:
                total = suma_filas
            filas.append({"ticker": viejo, "delta_mm": -total, "fecha": fecha, "url": url, "descripcion": None})

    #Una fila por cambio (con las columnas aunque no haya ninguno)
    return pd.DataFrame(filas, columns=COLS_CONV)


def liquidacion(fecha) -> date:
    """Licitación + 2 días hábiles (solo fines de semana; ignora feriados)."""
    #Arrancamos en la fecha de la licitación, sin zona horaria
    d = pd.Timestamp(fecha).tz_localize(None)

    #Avanzamos de a un día hasta haber pasado 2 días de lunes a viernes
    habiles = 0
    while habiles < 2:
        d += pd.Timedelta(days=1)
        #weekday(): 0 = lunes ... 4 = viernes, 5 y 6 = fin de semana
        if d.weekday() < 5:
            habiles += 1

    return d.date()


def es_titulo_de_resultado(titulo) -> bool:
    """True si el título de la noticia empieza con 'Resultado' (licitaciones, conversiones y mixtas)."""
    return _norm(titulo).startswith("resultado")


def eventos_noticias(desde=None, paginas=10) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lee las noticias 'Resultado ...' de Finanzas (de la más nueva a la más vieja) y devuelve (licitaciones, conversiones):
      - licitaciones: una fila por ticker y licitación (salida de parsear_resultado);
      - conversiones: ticker, delta_mm, fecha, url, descripcion (salida de parsear_conversion).
    Cada noticia pasa por los dos parsers y cada uno toma sus tablas: una noticia mixta aporta a los dos."""
    #Traemos el listado de noticias de Finanzas y nos quedamos con las de resultados
    lista = mecon.noticias("finanzas", paginas=paginas, desde=desde)
    lista = lista[lista["titulo"].map(es_titulo_de_resultado)]

    #Descargamos cada noticia y la pasamos por los dos parsers
    licitaciones = []
    conversiones = []
    for fecha, url in zip(lista["fecha"], lista["url"]):
        html = get_html(url)
        licitaciones.append(parsear_resultado(html, fecha, url))
        conversiones.append(parsear_conversion(html, fecha, url))

    return _concat(licitaciones), _concat(conversiones, COLS_CONV)


def historial_licitaciones(desde=None, paginas=10) -> pd.DataFrame:
    """Todas las filas de las noticias de resultados de licitación (una por ticker y licitación), incluidas las
    licitaciones por efectivo que vienen en la misma noticia que una conversión. Útil para precios de corte, TIREA, etc.
    La columna 'fecha' sale sin zona horaria (hora de Buenos Aires) para que se pueda exportar a Excel."""
    #Nos quedamos solo con las licitaciones
    lic = eventos_noticias(desde, paginas)[0]
    #Le sacamos la zona horaria a la fecha para que se pueda exportar a Excel
    if "fecha" in lic.columns and isinstance(lic["fecha"].dtype, pd.DatetimeTZDtype):
        lic["fecha"] = lic["fecha"].dt.tz_localize(None)
    return lic


def movimientos_noticias(corte) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(movimientos, ultimo, instrumentos):
      - movimientos de las noticias que liquidan después del corte del Excel (lo anterior ya está en el Excel), con las
        columnas de COLS_MOV;
      - el último 'VNO Total en Circulación' publicado por ticker (control);
      - un instrumento por ticker con su descripción, vencimiento y moneda según las noticias (COLS_INSTR_NOTICIAS)."""
    #Buscamos desde 10 días antes del corte, para no perder licitaciones que liquidan después del corte
    desde = (pd.Timestamp(corte) - pd.Timedelta(days=10)).date()
    lic, conv = eventos_noticias(desde)

    #Sin ticker no hay a qué instrumento sumarle la circulación (historial_licitaciones sí muestra esas filas)
    if not lic.empty and lic["ticker"].isna().any():
        for desc in lic.loc[lic["ticker"].isna(), "descripcion"]:
            warnings.warn(f"Licitación sin ticker, no se suma a la circulación: {desc[:100]!r}")
        lic = lic[lic["ticker"].notna()]

    #Una fila por movimiento: las licitaciones suman lo adjudicado; las conversiones ya traen el signo
    partes = []
    if not lic.empty:
        partes.append(pd.DataFrame({"fecha": lic["fecha"], "ticker": lic["ticker"], "concepto": "licitacion",
                                    "delta_mm": lic["vno_adjudicado"], "url": lic["url"]}))
    if not conv.empty:
        partes.append(pd.DataFrame({"fecha": conv["fecha"], "ticker": conv["ticker"], "concepto": "conversion",
                                    "delta_mm": conv["delta_mm"], "url": conv["url"]}))
    mov = _concat(partes, ["fecha", "ticker", "concepto", "delta_mm", "url"])

    if mov.empty:
        mov = pd.DataFrame(columns=COLS_MOV)
    else:
        #Solo cuenta lo que liquida después del corte
        mov["fecha_liquidacion"] = pd.to_datetime(mov["fecha"].map(liquidacion))
        mov = mov[mov["fecha_liquidacion"] > pd.Timestamp(corte)]
        mov = mov.assign(clave=mov["ticker"], fuente="noticia")[COLS_MOV]
    mov["delta_mm"] = mov["delta_mm"].astype(float)

    #Lo último informado por ticker: las noticias vienen de la más nueva a la más vieja
    if lic.empty:
        ultimo = pd.DataFrame(columns=["ticker", "circulacion_informada_mm", "fecha_informada"])
    else:
        ultimo = lic.drop_duplicates("ticker", keep="first")[["ticker", "vn_circulacion", "fecha"]]
        ultimo = ultimo.rename(columns={"vn_circulacion": "circulacion_informada_mm", "fecha": "fecha_informada"})

    #Datos de cada instrumento según las noticias (licitaciones y altas de conversiones; no los rescatados, que no
    #traen descripción): sirven para los instrumentos emitidos después del corte, que todavía no están en el Excel
    descripciones = _concat([lic[["ticker", "descripcion"]] if not lic.empty else pd.DataFrame(),
                             conv.loc[conv["descripcion"].notna(), ["ticker", "descripcion"]]], ["ticker", "descripcion"])
    instrumentos = descripciones.drop_duplicates("ticker", keep="first")
    instrumentos = pd.DataFrame({
        "ticker": instrumentos["ticker"],
        "instrumento": instrumentos["descripcion"],
        "vencimiento": instrumentos["descripcion"].map(_vencimiento_en_texto),
        "moneda_origen": instrumentos["descripcion"].map(_moneda_en_descripcion),
    }, columns=COLS_INSTR_NOTICIAS).reset_index(drop=True)

    return mov.reset_index(drop=True), ultimo, instrumentos


def _moneda_en_descripcion(descripcion) -> str:
    """Moneda de origen con la convención del Excel a partir de la descripción de la noticia: en dólares o vinculados
    al dólar 'USD' (su VN está en dólares; el Excel usa 'USD' para todas las LELINK), ajustados por CER 'UCP' (X, TZX;
    los duales CER/TAMAR van como 'ARP', igual que en el Excel), el resto 'ARP'."""
    texto = _norm(descripcion)
    #En dólares o vinculado al dólar
    if "dolar" in texto:
        return "USD"
    #Ajustado por CER (sacamos 'cero' para que 'cero cupón' no cuente como CER), salvo los duales
    if "cer" in texto.replace("cero", "").split() and "dual" not in texto:
        return "UCP"
    #El resto, pesos
    return "ARP"


# ---------------------------------------------------------------- Excel de colocaciones (en memoria)

def fecha_archivo(nombre) -> tuple[int, int, int]:
    """Nombre del archivo ('...coloc_31-10-2026.xlsx') -> tupla (año, mes, día)."""
    #Buscamos la fecha dd-mm-aaaa (o dd_mm_aa) en el nombre
    d, m, a = FECHA_ARCHIVO.search(nombre).groups()

    return (_anio4(a), int(m), int(d))


def ultimo_por_anio(urls:list) -> dict[int, str]:
    """
    urls: list[<str>] con los urls de los excels de las colocaciones del tesoro (ver 1era parte de colocaciones).
    output: dict con los años con colocaciones activas como keys y el último url disponible de ese año como value.
    """

    #Definimos el diccionario
    elegidos = {}
    for u in urls:
        #Buscamos el nombre del archivo al final del url
        nombre = u.rsplit("/", 1)[-1]
        #Definimos una tupla con la fecha (año,mes,dia)
        f = fecha_archivo(nombre)
        #Nos fijamos si existe la key del año, y si existe nos fijamos si tiene una fecha más reciente
        if f[0] not in elegidos or f > elegidos[f[0]][0]:
            #Asignamos
            elegidos[f[0]] = (f, u)
    #Ahora que tenemos el url más nuevo para cada año podemos dejar el diccionario con el formato final
    for a in elegidos.keys():
        (_,u) = elegidos[a]
        elegidos[a] = u
    #Devolvemos el diccionario ordenado
    return dict(sorted(elegidos.items()))


def _fecha(x) -> date | None:
    """Serial de Excel, datetime o texto con 'dd-mm-aaaa' (se toma la última) -> date."""
    #Caso texto: buscamos todas las fechas dd-mm-aaaa y nos quedamos con la última
    if isinstance(x, str):
        fechas = fechas_en(x)
        #Recorremos de la última a la primera y devolvemos la última que sea una fecha real:
        #como se aceptan varios formatos ('31/4/2027', '3/31/2023') puede aparecer una combinación imposible
        for dia, mes, anio in reversed(fechas):
            try:
                return date(_anio4(anio), int(mes), int(dia))
            #Mes > 12, o día que no existe en ese mes: probamos con la anterior
            except ValueError:
                continue
        #Si había algo con forma de fecha pero ninguna era válida, avisamos
        if fechas:
            warnings.warn(f"Texto con forma de fecha pero no es una fecha válida (se ignora): {x!r}", stacklevel=2)
        return None

    #Celda vacía
    if pd.isna(x):
        return None

    #Caso número: es un serial de Excel (días desde el 30/12/1899)
    if isinstance(x, (int, float)):
        return pd.to_datetime(x, unit="D", origin="1899-12-30").date()

    #Caso fecha (datetime, Timestamp)
    return pd.Timestamp(x).date()


def es_encabezado(celda) -> bool:
    """True si la celda es el título de columna que marca el inicio de un bloque."""
    texto = _norm(celda)
    return texto.startswith("nombre del instrumento") or texto == "instrumento"


def ticker_de(nombre, ley=None, anio_archivo=None) -> str | None:
    """Nombre del instrumento -> ticker, o None si no tiene (el motivo lo da tickers.motivo_sin_ticker).
    Equivale a tickers.ticker(nombre, ley); anio_archivo se mantiene por compatibilidad y no se usa."""
    return tickers.ticker(nombre, ley)


def sin_estilos_con_nombre(contenido) -> bytes:
    """Saca los 'estilos con nombre' de un .xlsx (bytes) y devuelve el .xlsx resultante (bytes).
    Los Excel 2022-2024 traen ~51.000 estilos con nombre basura y openpyxl tarda ~90 s en abrir cada uno.
    No cambia los datos: se mantienen los formatos de celda (cellXfs), que es lo que usa openpyxl para reconocer fechas.
    """
    #Un .xlsx es un zip: abrimos el original y armamos uno nuevo en memoria
    entrada = zipfile.ZipFile(BytesIO(contenido))
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        #Copiamos cada archivo del zip; solo modificamos el de estilos
        for item in entrada.infolist():
            datos = entrada.read(item.filename)
            if item.filename == "xl/styles.xml":
                s = datos.decode("utf-8")
                #Dejamos un único estilo con nombre ('Normal')
                s = re.sub(r"<cellStyleXfs\b.*?</cellStyleXfs>",
                           '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>',
                           s, flags=re.S)
                s = re.sub(r"<cellStyles\b.*?</cellStyles>",
                           '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>',
                           s, flags=re.S)
                #Los formatos de celda apuntaban a esos estilos: los apuntamos todos a 'Normal'
                s = re.sub(r"<cellXfs\b.*?</cellXfs>", lambda m: re.sub(r'xfId="\d+"', 'xfId="0"', m.group(0)),
                           s, flags=re.S)
                datos = s.encode("utf-8")
            z.writestr(item, datos)
    return salida.getvalue()


def leer_colocaciones(contenido, anio_archivo=None) -> pd.DataFrame:
    """Un Excel de colocaciones (bytes) -> una fila por operación: hoja, tipo_hoja, instrumento, ticker,
    vencimiento, fecha_colocacion, vn_mm, moneda_origen, amortizacion, baja_instrumento, baja_ticker, baja_vn_mm.
    Cada hoja puede tener varios bloques: se detectan buscando la fila de encabezado ('Nombre del Instrumento').
    """
    #Lista donde vamos juntando un diccionario por cada operación
    filas = []

    #Leemos todas las hojas del Excel sin encabezado: {nombre_hoja: DataFrame crudo}
    hojas = pd.read_excel(BytesIO(sin_estilos_con_nombre(contenido)), sheet_name=None, header=None)

    for hoja, crudo in hojas.items():

        #HOJAS es el diccionario que clasifica las hojas según el contenido
        #Las hojas que no nos interesan no están en el diccionario
        #Si la hoja no nos importa HOJAS.get(nombre_normalizado) = None

        #Normalizamos el nombre de la hoja (sin tildes, solo letras a-z) y vemos qué tipo de hoja es
        nombre_normalizado = re.sub(r"[^a-z]", "", _norm(hoja))
        tipo_hoja = HOJAS.get(nombre_normalizado)

        #Si no es una hoja que nos interese, pasamos a la siguiente
        if tipo_hoja is None:
            continue

        #Buscamos las filas de encabezado: cada una es el comienzo de un bloque de la hoja
        inicios = []
        for i in range(len(crudo)):
            if es_encabezado(crudo.iat[i, 0]):
                inicios.append(i)

        #Procesamos cada bloque
        for k in range(len(inicios)):
            #Inicio del bloque (1era fila) sobre el que estamos trabajando
            i = inicios[k]

            #El bloque termina donde empieza el siguiente (o al final de la hoja si es el último)
            if k + 1 < len(inicios):
                fin = inicios[k + 1]
            else:
                fin = len(crudo)

            #Encabezados de este bloque (fila i); buscar_columna los normaliza
            encabezados = list(crudo.iloc[i])

            #Posición (índice de columna) de cada dato que buscamos
            c_vn = buscar_columna(encabezados, "valor nominal")
            c_venc = buscar_columna(encabezados, "vencimiento")
            c_fc = buscar_columna(encabezados, "fecha colocacion")
            c_mon = buscar_columna(encabezados, "moneda de origen")
            c_am = buscar_columna(encabezados, "amortizacion")
            c_ley = buscar_columna(encabezados, "legislacion")
            c_binst = buscar_columna(encabezados, "instrumento a dar de baja")
            c_bvn = buscar_columna(encabezados, "valor a dar de baja")

            #Sin columna de valor nominal no hay nada que leer en este bloque
            if c_vn is None:
                continue

            #Recorremos las filas de datos del bloque (debajo del encabezado)
            for j in range(i + 1, fin):
                fila_cruda = crudo.iloc[j]
                nombre = fila_cruda.iloc[0]

                #Saltamos celdas vacías o que no son texto
                if not isinstance(nombre, str):
                    continue

                #Saltamos notas "(...)" y filas de totales
                if _norm(nombre).startswith(("(", "total")):
                    continue

                #Valor nominal: si no es un número, no es una operación
                vn = pd.to_numeric(fila_cruda.iloc[c_vn], errors="coerce")
                if pd.isna(vn):
                    continue

                #Instrumento a dar de baja (solo si es texto)
                baja = valor(fila_cruda, c_binst)
                if not isinstance(baja, str):
                    baja = None

                #Legislación (solo si es texto), la usamos para armar el ticker
                ley = valor(fila_cruda, c_ley)
                if not isinstance(ley, str):
                    ley = None

                #Ticker del instrumento colocado y del dado de baja
                ticker = ticker_de(nombre, ley, anio_archivo)
                if baja is not None:
                    baja_ticker = ticker_de(baja, anio_archivo=anio_archivo)
                else:
                    baja_ticker = None

                #Vencimiento: primero la columna; si no está, lo intentamos sacar del nombre
                vencimiento = _fecha(valor(fila_cruda, c_venc))
                venc_nombre = _fecha(nombre)
                if not vencimiento:
                    vencimiento = venc_nombre
                elif venc_nombre and abs((pd.Timestamp(vencimiento) - pd.Timestamp(venc_nombre)).days) > 7:
                    #El ticker sale de la fecha del nombre: si la columna dice otra cosa (error del Excel), manda el nombre
                    warnings.warn(f"Vencimiento de la columna ({vencimiento}) distinto al del nombre ({venc_nombre}) en "
                                  f"'{nombre.strip()}': se usa el del nombre", stacklevel=2)
                    vencimiento = venc_nombre

                #Valor nominal dado de baja: 0.0 si el bloque no tiene esa columna
                if c_bvn is not None:
                    baja_vn = pd.to_numeric(fila_cruda.iloc[c_bvn], errors="coerce")
                else:
                    baja_vn = 0.0

                #Armamos la fila de la operación y la agregamos a la lista
                fila = {
                    "hoja": hoja,
                    "tipo_hoja": tipo_hoja,
                    "instrumento": nombre.strip(),
                    "ticker": ticker,
                    "motivo_sin_ticker": tickers.motivo_sin_ticker(nombre, ley),
                    "vencimiento": vencimiento,
                    "fecha_colocacion": _fecha(valor(fila_cruda, c_fc)),
                    "vn_mm": vn,
                    "moneda_origen": valor(fila_cruda, c_mon),
                    "amortizacion": valor(fila_cruda, c_am),
                    "baja_instrumento": baja,
                    "baja_ticker": baja_ticker,
                    "baja_vn_mm": baja_vn,
                    "anio_archivo": anio_archivo,
                }
                filas.append(fila)

    #Una fila por operación
    return pd.DataFrame(filas)

def colocaciones(anios=None) -> pd.DataFrame:
    """Descarga en memoria el Excel de cada año (el corte más reciente) y devuelve todas las operaciones.
    anios: lista de años (por defecto todos los que figuran en la página).
    """
    #Hacemos la sopa
    html = get_html(INDICE)
    soup = BeautifulSoup(html, "html.parser")
    #Armamos una lista de tags <a> tal que su atributo href termine en xlsx
    excel_list = soup.select('a[href$=".xlsx"]')

    #Armamos una lista con los URLs de excel_list
    urls = []

    for a in excel_list:
        #Obtenemos el link al excel
        href = a["href"]
        #Formamos el url completo con la página del MECON
        url_completo = urljoin(INDICE,href)
        #Armamos la lista de urls completos con todos los excels
        urls.append(url_completo)

    #Nos fijamos cuáles de los urls contienen la frase "coloc" en el nombre de su excel
    filtradas = []

    for u in urls:
        #Nos quedamos con el nombre del archivo (lo que está después de la última "/")
        nombre = u.rsplit("/", 1)[-1]

        #Agregamos los urls tales que "coloc" figura en el nombre
        if re.search(r"coloc", nombre, re.I):
            filtradas.append(u)

    #Tenemos una lista con todos los urls que tienen links a excels de colocaciones de deuda del tesoro
    urls = filtradas
    #Creamos el diccionario con el último url de cada año
    elegidos = ultimo_por_anio(urls)

    #Creamos una lista con los bytes de cada uno de los excels de los urls
    partes = []

    #Guardamos la fecha de corte más reciente entre los archivos elegidos
    fecha_maxima = None

    for anio, url in elegidos.items():
        #Nos fijamos si anios = []/None o si anio \in anios
        if not anios or anio in anios:
            parte = leer_colocaciones(get_bytes(url),anio)
            #Creamos la lista de dataframes de colocaciones
            partes.append(parte)

            #Nos quedamos con el nombre del archivo (lo que está después de la última "/")
            nombre_archivo = url.rsplit("/", 1)[-1]

            #Extraemos la fecha del nombre del archivo (tupla tipo (año, mes, día))
            fecha = fecha_archivo(nombre_archivo)

            #Actualizamos la máxima si es la primera o si esta es más reciente
            if fecha_maxima is None or fecha > fecha_maxima:
                fecha_maxima = fecha

    col = pd.concat(partes, ignore_index=True)

    #Convertimos la tupla (año, mes, día) en un objeto date y la guardamos como atributo
    if fecha_maxima is not None:
        col.attrs["corte"] = date(*fecha_maxima)

    return col


def amortiza_integra(amortizaciones) -> bool:
    """True si todos los textos de amortización (no vacíos) dicen 'íntegra' (amortiza todo al vencimiento)."""
    #Normalizamos los textos no vacíos y nos fijamos si todos dicen 'integra'
    textos = amortizaciones.dropna().map(_norm)
    return bool(textos.str.contains("integra").all())


def _con_claves(col) -> pd.DataFrame:
    """Agrega a las operaciones del Excel la clave del instrumento (`clave`) y la del dado de baja (`clave_baja`).
    La clave es el ticker o, si no tiene, el nombre canónico (clave_nombre): así las variantes de escritura de un mismo
    instrumento ('( R )', '***', '16-6-2023' vs '16-06-2023') caen en una sola clave y las bajas se descuentan donde corresponde."""
    #Un ticker que reúne vencimientos muy distintos suele ser dos bonos distintos (ej.: la regla TX{año} no distingue dos BONCER
    #con cupón del mismo año). Sumarlos mezclaría bonos: a esos tickers los anulamos y cada bono queda con su nombre como clave.
    vencimientos = pd.to_datetime(col["vencimiento"], errors="coerce")
    por_ticker = vencimientos.groupby(col["ticker"])
    #Días entre el vencimiento más lejano y el más cercano de cada ticker
    dispersion = (por_ticker.max() - por_ticker.min()).dt.days
    ambiguos = sorted(dispersion[dispersion > 7].index)
    if ambiguos:
        warnings.warn("Ticker que junta vencimientos distintos (se anula y se usa el nombre como clave): " + ", ".join(
            f"{k} ({', '.join(sorted(str(v.date()) for v in vencimientos[col['ticker'] == k].dropna().unique()))})"
            for k in ambiguos), stacklevel=3)
        col = col.assign(ticker=col["ticker"].where(~col["ticker"].isin(ambiguos)),
                         baja_ticker=col["baja_ticker"].where(~col["baja_ticker"].isin(ambiguos)))

    #Motivo de los que quedan sin ticker (solo donde ticker es None): el de tickers.py, o 'Ticker ambiguo' si se anuló arriba
    if "motivo_sin_ticker" in col:
        motivo = col["motivo_sin_ticker"]
    else:
        motivo = col["instrumento"].map(tickers.motivo_sin_ticker)
    if ambiguos:
        motivo = motivo.where(motivo.notna() | col["ticker"].notna(), "Ticker ambiguo (junta vencimientos distintos)")
    col = col.assign(motivo_sin_ticker=motivo.where(col["ticker"].isna()))

    #Clave de cada operación: el ticker; si no tiene, la del grupo sin ticker (junta las grafías de un mismo bono que no
    #cotiza, ver tickers.SIN_TICKER); si no, el nombre canónico
    clave = (col["ticker"].fillna(col["instrumento"].map(tickers.grupo_sin_ticker))
             .fillna(col["instrumento"].map(clave_nombre)))
    #Lo mismo para el instrumento dado de baja
    clave_baja = (col["baja_ticker"].fillna(col["baja_instrumento"].map(tickers.grupo_sin_ticker))
                  .fillna(col["baja_instrumento"].map(clave_nombre)))
    return col.assign(clave=clave, clave_baja=clave_baja)


def movimientos_excel(col) -> pd.DataFrame:
    """Libro de movimientos del Excel (`col` con claves, ver _con_claves), con las columnas de COLS_MOV:
      - una fila por operación, con delta_mm = VN colocado y concepto 'colocacion' (hojas de colocaciones y de canjes),
        'otras' (otras operaciones) o 'isp' (colocaciones intra sector público, que no suman a la circulación);
      - una fila por baja de canje, con concepto 'baja', delta_mm negativo y la clave del instrumento dado de baja.
    La fecha es la de colocación/liquidación del Excel (NaT si la celda está vacía)."""
    #Fecha de cada operación y hoja de la que salió
    fecha = pd.to_datetime(col["fecha_colocacion"], errors="coerce")
    fuente = "excel: " + col["hoja"].astype(str)

    #Una fila por alta, con el VN colocado
    altas = pd.DataFrame({"fecha_liquidacion": fecha, "clave": col["clave"], "ticker": col["ticker"],
                          "concepto": col["tipo_hoja"].replace({"canje": "colocacion"}),
                          "delta_mm": col["vn_mm"].astype(float), "fuente": fuente, "url": None})

    #Operaciones que dan de baja algo (valor a dar de baja distinto de cero)
    b = col["baja_vn_mm"].fillna(0) != 0
    bajas = pd.DataFrame({"fecha_liquidacion": fecha[b], "clave": col.loc[b, "clave_baja"],
                          "ticker": col.loc[b, "baja_ticker"], "concepto": "baja",
                          "delta_mm": -col.loc[b, "baja_vn_mm"].astype(float), "fuente": fuente[b], "url": None})

    return _concat([altas, bajas], COLS_MOV)[COLS_MOV]


def circulacion_excel(col, fecha=None) -> pd.DataFrame:
    """Una fila por instrumento: emitido, otras, intra sector público, bajas y circulación según el Excel.
    Se arma sumando el libro de movimientos del Excel (movimientos_excel) por clave y concepto.
    fecha: si se pasa, solo cuentan las operaciones liquidadas hasta esa fecha (las que no tienen fecha cuentan siempre);
    si no, todo lo que hay en el Excel (la circulación al corte).

    Las bajas que no encuentran ningún instrumento emitido NO son filas (darían circulación negativa): se devuelven aparte en
    `resultado.attrs["bajas_sin_alta"]` como lista de dicts (clave, nombre tal cual figura en el Excel, ticker, monto;
    `pd.DataFrame(...)` la vuelve tabla). Si usás `anios`, es normal
    que aparezcan bajas de instrumentos emitidos en un año no cargado."""
    #Armamos el libro de movimientos del Excel y, si hay fecha, sacamos lo liquidado después
    col = _con_claves(col)
    mov = movimientos_excel(col)
    if fecha is not None:
        mov = mov[~(mov["fecha_liquidacion"] > pd.Timestamp(fecha))]

    #Suma por clave y concepto (0.0 donde no hubo operaciones)
    sumas = mov.groupby(["clave", "concepto"])["delta_mm"].sum().unstack(fill_value=0.0)
    sumas = sumas.reindex(columns=["colocacion", "otras", "isp", "baja"], fill_value=0.0)

    #Solo son filas las claves con alguna operación propia: una baja cuya clave no tiene altas no crea una fila nueva
    con_alta = sorted(mov.loc[mov["concepto"] != "baja", "clave"].dropna().unique())
    sumas = sumas.reindex(con_alta, fill_value=0.0)
    out = pd.DataFrame({"emitido_mm": sumas["colocacion"],
                        "otras_mm": sumas["otras"],
                        "intra_sp_mm": sumas["isp"],
                        "bajas_mm": 0.0 - sumas["baja"]})
    out.index.name = "clave"

    #Operaciones que dan de baja algo (para el diagnóstico de bajas huérfanas)
    baja = col[col["baja_vn_mm"].fillna(0) != 0]

    #Bajas huérfanas: la clave del instrumento dado de baja no figura en ninguna operación del Excel
    sin_alta = baja[~baja["clave_baja"].isin(set(col["clave"]))]
    cols_diag = ["clave", "baja_instrumento", "baja_ticker", "bajas_mm", "operaciones"]
    if sin_alta.empty:
        huerfanas = pd.DataFrame(columns=cols_diag)
    else:
        huerfanas = (sin_alta.groupby("clave_baja")
                     .agg(baja_instrumento=("baja_instrumento", lambda s: " | ".join(sorted(set(s.dropna())))),
                          baja_ticker=("baja_ticker", "first"),
                          bajas_mm=("baja_vn_mm", "sum"),
                          operaciones=("baja_vn_mm", "size"))
                     .reset_index().rename(columns={"clave_baja": "clave"})
                     .sort_values("bajas_mm", ascending=False).reset_index(drop=True))

    #Datos descriptivos de cada instrumento: tomamos los de la colocación más reciente
    ordenado = col.sort_values("fecha_colocacion")
    meta = ordenado.groupby("clave").agg(
        instrumento=("instrumento", "last"),
        vencimiento=("vencimiento", "last"),
        moneda_origen=("moneda_origen", "last"),
        amortiza_al_vencimiento=("amortizacion", amortiza_integra),
        ticker=("ticker", "last"),
        motivo_sin_ticker=("motivo_sin_ticker", "last"),
    )
    out = out.join(meta)

    #Si una clave tiene forma de ticker (aparece solo como instrumento dado de baja) la usamos como ticker
    claves = pd.Series(out.index, index=out.index)
    es_ticker = claves.str.fullmatch(r"[A-Z0-9]{4,6}")
    out["ticker"] = out["ticker"].fillna(claves.where(es_ticker))

    #Circulación según el Excel (al corte, o a `fecha`)
    out["circulacion_excel_mm"] = out["emitido_mm"] + out["otras_mm"] - out["bajas_mm"]

    out = out.reset_index()
    #Se guarda como lista de dicts, no como DataFrame: pandas < 3 compara los attrs con '==' en concat/merge/print
    #y un DataFrame ahí tira "The truth value of a DataFrame is ambiguous". pd.DataFrame(...) lo reconstruye.
    out.attrs["bajas_sin_alta"] = huerfanas[cols_diag].to_dict("records")
    return out


def bajas_sin_alta(anios=None) -> pd.DataFrame:
    """Bajas de canjes cuyo instrumento no aparece emitido en los Excel cargados (una fila por clave: nombre tal cual figura
    en el Excel, ticker, monto). Sirve para detectar claves que no se emparejan (el mismo instrumento escrito distinto en el
    alta y en la baja) o instrumentos anteriores a 2020."""
    #Calculamos la circulación del Excel y nos quedamos con el diagnóstico que guarda en attrs
    registros = circulacion_excel(colocaciones(anios)).attrs["bajas_sin_alta"]
    return pd.DataFrame(registros, columns=["clave", "baja_instrumento", "baja_ticker", "bajas_mm", "operaciones"])


def estado_vencimiento(vencimiento, hoy=None) -> str | None:
    """'Vigente' si el vencimiento es hoy o posterior, 'Vencido' si ya pasó, None si no hay vencimiento."""
    #Sin vencimiento no hay estado
    if vencimiento is None or pd.isna(vencimiento):
        return None
    #Comparamos contra hoy (o contra la fecha que nos pasen)
    hoy = hoy or date.today()
    return "Vigente" if pd.Timestamp(vencimiento).date() >= hoy else "Vencido"


def instrumentos_sin_ticker(anios=None) -> pd.DataFrame:
    """Instrumentos del Excel a los que tickers.py no pudo asignar ticker, con lo que mueven.
    Una fila por nombre de instrumento: instrumento, vencimiento, moneda_origen, emitido_mm, otras_mm, bajas_mm,
    circulacion_excel_mm. Sirve para saber qué reglas faltan en tickers.py."""
    #Circulación al corte por instrumento
    base = circulacion_excel(colocaciones(anios))

    #Nos quedamos con los que no tienen ticker
    sin = base[base["ticker"].isna()].copy()

    #Nombre a mostrar: el instrumento, si no la clave, y si no '(sin nombre)'
    nombre = sin["instrumento"].where(sin["instrumento"].notna(), sin["clave"])
    sin["instrumento"] = nombre.fillna("(sin nombre)")

    cols = ["instrumento", "motivo_sin_ticker", "vencimiento", "moneda_origen", "emitido_mm", "otras_mm", "bajas_mm",
            "circulacion_excel_mm"]
    return sin[cols].sort_values("vencimiento").reset_index(drop=True)


def movimientos(anios=None) -> pd.DataFrame:
    """Libro de movimientos completo: Excel + noticias que liquidan después de su corte. Una fila por movimiento:
    fecha_liquidacion, clave, ticker, concepto, delta_mm, fuente, url.
    concepto: 'colocacion', 'otras', 'isp' (intra sector público, no suma a la circulación) y 'baja' (del Excel);
    'licitacion' y 'conversion' (de las noticias).
    La circulación de un instrumento a una fecha es la suma de delta_mm (sin 'isp') de sus filas hasta esa fecha;
    cada fila dice de dónde salió (hoja del Excel o url de la noticia). attrs["corte"]: fecha del Excel más reciente."""
    #Leemos los Excel y las noticias posteriores a su corte
    col = colocaciones(anios)
    corte = col.attrs["corte"]
    mov_noticias, _, _ = movimientos_noticias(corte)

    #Juntamos los dos libros y los ordenamos por fecha de liquidación
    out = _concat([movimientos_excel(_con_claves(col)), mov_noticias], COLS_MOV)
    out = out.sort_values("fecha_liquidacion", kind="stable").reset_index(drop=True)
    out.attrs["corte"] = corte
    return out


def circulacion_por_ticker(ticker=None, anios=None, fecha=None, vencimiento_desde=VENCIMIENTO_MINIMO) -> pd.DataFrame:
    """VN en circulación de un ticker (en millones de la moneda del instrumento), hoy o a una fecha.

    circulacion_por_ticker("S29E7")                      -> una fila, con todo lo conocido
    circulacion_por_ticker("S29E7", fecha="2026-09-30")  -> una fila, con lo liquidado hasta esa fecha
    circulacion_por_ticker()                             -> una fila por instrumento
    vencimiento_desde: solo se devuelven los instrumentos que vencen ese día o después (por defecto 01-01-2025;
    None para todos). Los que no tienen vencimiento conocido se mantienen.
    Columnas: ticker, motivo_sin_ticker (por qué no tiene ticker, ver tickers.motivo_sin_ticker), instrumento, vencimiento, estado, moneda_origen, emitido_mm, otras_mm, bajas_mm, posterior_mm,
    circulacion_calculada_mm, amortiza_al_vencimiento, corte_excel, circulacion_informada_mm, fecha_informada (lo publicado por el Ministerio, de control),
    fuente ('excel'; o 'noticias' para un instrumento emitido después del corte del Excel, que todavía no figura en él:
    sus datos salen de las noticias, emitido_mm es 0, toda su circulación está en posterior_mm y amortiza_al_vencimiento
    queda vacío).
    `estado` es "Vigente" o "Vencido" según el vencimiento vs. hoy (o vs. `fecha`). Un instrumento Vencido conserva en
    `circulacion_calculada_mm` lo que había al vencimiento (emitido neto de canjes): no se lleva a cero, así se ve cuánto quedaba al vencer.
    Las bajas de canjes que no encuentran su instrumento no son filas: están en `resultado.attrs["bajas_sin_alta"]`.
    Es la suma del libro de movimientos (ver `movimientos`): el Excel hasta su corte y las noticias después."""
    #Normalizamos el ticker pedido (sin espacios y en mayúsculas)
    if ticker:
        ticker = ticker.strip().upper()
    else:
        ticker = None
    if fecha is not None:
        fecha = pd.Timestamp(fecha).normalize()

    #Leemos los Excel y sumamos sus movimientos (hasta `fecha`, si se pasó)
    col = colocaciones(anios)
    corte = col.attrs["corte"]
    base = circulacion_excel(col, fecha).assign(fuente="excel")
    bajas_huerfanas = base.attrs.get("bajas_sin_alta")
    tickers_excel = set(base["ticker"].dropna())

    #Movimientos posteriores al corte (licitaciones y conversiones) y lo último informado por el Ministerio.
    #Si la fecha pedida es anterior al corte, el Excel ya tiene todo y no hace falta leer noticias.
    if fecha is not None and fecha.date() <= corte:
        mov = pd.DataFrame(columns=COLS_MOV)
        ultimo = pd.DataFrame(columns=["ticker", "circulacion_informada_mm", "fecha_informada"])
        instrumentos = pd.DataFrame(columns=COLS_INSTR_NOTICIAS)
    else:
        mov, ultimo, instrumentos = movimientos_noticias(corte)
        if fecha is not None:
            mov = mov[mov["fecha_liquidacion"] <= fecha]
            dia_informado = pd.to_datetime(ultimo["fecha_informada"]).dt.tz_localize(None).dt.normalize()
            ultimo = ultimo[dia_informado <= fecha]

    #Instrumentos emitidos después del corte: están en las noticias pero todavía no en el Excel. Se agregan con lo que
    #dicen las noticias (fuente 'noticias'): toda su circulación es posterior al corte. Solo con todos los años
    #cargados: si se usa `anios`, un ticker ausente del Excel puede ser de un año no cargado y no algo nuevo.
    if anios is None:
        nuevos = instrumentos[~instrumentos["ticker"].isin(tickers_excel) & instrumentos["ticker"].isin(set(mov["ticker"]))]
        if not nuevos.empty:
            nuevos = nuevos.assign(emitido_mm=0.0, otras_mm=0.0, intra_sp_mm=0.0, bajas_mm=0.0, circulacion_excel_mm=0.0,
                                   amortiza_al_vencimiento=None, fuente="noticias")
            base = pd.concat([base, nuevos], ignore_index=True)

    #Sacamos los instrumentos que vencieron antes de `vencimiento_desde` (los sin vencimiento quedan)
    if vencimiento_desde is not None:
        vencimientos = pd.to_datetime(base["vencimiento"], errors="coerce")
        base = base[vencimientos.isna() | (vencimientos >= pd.Timestamp(vencimiento_desde))]

    #Si pidieron un ticker que no está ni en los Excel ni en las noticias posteriores al corte, avisamos
    if ticker and ticker not in set(base["ticker"].dropna()):
        raise ValueError(f"{ticker} no figura en los Excel de colocaciones ni en las noticias posteriores a su corte "
                         f"({corte}): o no estaba emitido a esa fecha, o vence antes de {vencimiento_desde} (probá con "
                         "vencimiento_desde=None). Si el instrumento es de un año que no se cargó, probá sin `anios`; "
                         "si no, puede faltar una regla en tickers.py.")

    #Sumamos los movimientos posteriores por ticker (0.0 si no hubo)
    posterior = mov.groupby("ticker")["delta_mm"].sum().astype(float).rename("posterior_mm")
    out = base[base["ticker"] == ticker] if ticker else base
    out = out.merge(posterior, how="left", left_on="ticker", right_index=True)
    out["posterior_mm"] = out["posterior_mm"].fillna(0.0)

    #Circulación = la del Excel + lo posterior al corte
    out["circulacion_calculada_mm"] = out["circulacion_excel_mm"] + out["posterior_mm"]
    out["corte_excel"] = corte
    #Estado vigente/vencido contra hoy (o contra `fecha`)
    hoy = fecha.date() if fecha is not None else None
    out["estado"] = out["vencimiento"].map(lambda v: estado_vencimiento(v, hoy))

    #Agregamos lo informado por el Ministerio, de control
    out = out.merge(ultimo, how="left", on="ticker")

    #Dejamos las columnas en orden y ordenamos por vencimiento
    cols = ["ticker", "motivo_sin_ticker", "instrumento", "vencimiento", "estado", "moneda_origen", "emitido_mm", "otras_mm", "bajas_mm",
            "posterior_mm", "circulacion_calculada_mm", "amortiza_al_vencimiento", "corte_excel", "circulacion_informada_mm",
            "fecha_informada", "fuente"]
    resultado = out[cols].sort_values("vencimiento").reset_index(drop=True)
    resultado.attrs["bajas_sin_alta"] = bajas_huerfanas
    return resultado
