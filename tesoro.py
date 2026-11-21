"""Instrumentos del Tesoro: VN en circulación por ticker.

Fuentes (todas NO oficiales para scraping: pueden cambiar sin aviso). Nada se guarda en disco:
  1. Excel de "Colocaciones de deuda" (argentina.gob.ar): todo lo emitido y lo dado de baja en canjes, leído en memoria.
  2. Noticias de resultados de licitación y de conversión (Secretaría de Finanzas): lo posterior al corte del Excel,
     y el 'VNO Total en Circulación' publicado, que sirve de control.

circulacion = emitido + otras operaciones - dado de baja en canjes + cambios posteriores al corte del Excel.
Es exacta solo para instrumentos que amortizan íntegramente al vencimiento (columna `amortiza_al_vencimiento`).
Los canjes posteriores al corte que no vengan en una noticia de conversión no se pueden incorporar."""
import re
import unicodedata
import warnings
import zipfile
from datetime import date
from io import BytesIO, StringIO
from urllib.parse import urljoin
import pandas as pd
from bs4 import BeautifulSoup
from . import mecon
from ._util import get_html, get_bytes, fechas_en, fechas_a_guiones
from . import aux_tesoro
from .tickers import ticker as ticker_2020

# Página del MECON con los links a los Excel de colocaciones
INDICE = "https://www.argentina.gob.ar/economia/finanzas/deudapublica/colocacionesdedeuda"

# Nombres de los meses, en orden, para pasar 'marzo' -> 3
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]

# Ticker entre paréntesis seguido de un guion: '(S29E7 - ...' o '(S29E7 – ...' (guion largo)
TICKER = re.compile(r"\(([A-Z0-9]{4,6})\s*[-–]")

# Fecha de vencimiento escrita en texto: 'VENCIMIENTO 29 DE ENERO DE 2027'
VENCIMIENTO = re.compile(r"VENCIMIENTO (\d{1,2}) DE (\w+) DE (\d{4})", re.I)

"""
Regex para una expresión de la forma: dd-_dd-_dd o dd-_dd-_dddd que (al momento de publiación)
es como es el tesoro muestra las fechas.
"""
FECHA_ARCHIVO = re.compile(r"(\d{2})[-_](\d{2})[-_](\d{4}|\d{2})(?!\d)")

# Nombre de hoja (solo letras, minúsculas) -> qué representa. Las tres últimas son del formato 2020.
HOJAS = {"bonos": "colocacion", "letras": "colocacion", "letrasisp": "isp", "canjesconversiones": "canje",
         "otrasoperaciones": "otras", "colocaciones": "colocacion", "otrascolocaciones": "otras",
         "canje": "colocacion"}


def _norm(texto):
    """Minúsculas, sin acentos y con los espacios colapsados ('Instrumento  a dar de baja' -> '... a dar ...')."""
    # Separamos cada letra de su acento ('á' -> 'a' + '´')
    t = unicodedata.normalize("NFKD", str(texto))

    # Pasamos a ASCII descartando lo que no entra (los acentos sueltos)
    t = t.encode("ascii", "ignore").decode()

    # Reemplazamos cualquier tira de espacios (o tabs, saltos de línea) por un único espacio
    t = re.sub(r"\s+", " ", t)

    # Sacamos los espacios de los extremos y pasamos todo a minúsculas
    return t.strip().lower()


def a_numero(texto):
    """'$ 4.976.326' -> 4976326.0 · '1.041,92' -> 1041.92 · '27,47%' -> 0.2747 · '-' -> nan"""
    # Sacamos las notas al pie: (*) (**)
    t = re.sub(r"\(\*+\)", "", str(texto))

    # Nos fijamos si es un porcentaje antes de borrar el '%'
    es_porcentaje = "%" in t

    # Nos quedamos solo con dígitos, comas, puntos y el signo menos (saca $, USD, espacios, %)
    t = re.sub(r"[^\d,.\-]", "", t)

    # Si no quedó nada (o solo un guion) no hay número
    if t in ("", "-"):
        return float("nan")

    # Formato argentino: el punto separa miles y la coma los decimales
    t = t.replace(".", "")
    t = t.replace(",", ".")
    valor = float(t)

    # Si era porcentaje lo pasamos a proporción (27,47% -> 0.2747)
    if es_porcentaje:
        return valor / 100
    return valor


# ---------------------------------------------------------------- noticias (resultados y conversiones)

def _tablas(html):
    """Tablas de la noticia (solo las del <article>). Lista vacía si no hay."""
    # Hacemos la sopa y buscamos el <article>, que es donde está el cuerpo de la noticia
    soup = BeautifulSoup(html, "html.parser")
    articulo = soup.find("article")

    # Si hay <article> leemos solo eso; si no, la página entera
    if articulo:
        fuente = str(articulo)
    else:
        fuente = html

    # pd.read_html devuelve una lista de DataFrames (uno por <table>) y tira ValueError si no hay ninguna
    try:
        return pd.read_html(StringIO(fuente))
    except ValueError:
        return []


def columna_que_contiene(columnas, clave):
    """columnas: dict {encabezado normalizado: encabezado original}.
    Devuelve el encabezado original de la primera columna cuyo nombre normalizado contiene 'clave' (o None)."""
    for normalizado, original in columnas.items():
        if clave in normalizado:
            return original
    return None


def numero_o_nan(fila, columna):
    """El valor de la fila en esa columna pasado a número, o nan si la tabla no tiene esa columna."""
    if columna:
        return a_numero(fila[columna])
    return float("nan")


def parsear_resultado(html, fecha, url):
    """Todas las filas de las tablas de una noticia 'Resultado de la licitación'."""
    # Lista donde vamos juntando un diccionario por cada instrumento licitado
    filas = []

    # La tabla 0 es el resumen de la licitación: la descartamos
    tablas = _tablas(html)[1:]

    for tabla in tablas:

        # Diccionario {encabezado normalizado: encabezado original} para buscar columnas por texto
        cols = {}
        for c in tabla.columns:
            cols[_norm(c)] = c

        # Sin columna de circulación no nos sirve (pasa en conversiones y comunicados de precio)
        circ = columna_que_contiene(cols, "circulacion")
        if circ is None:
            warnings.warn(f"{url}: tabla sin columna de circulación, se saltea")
            continue

        # Posición de cada dato que buscamos (None si la tabla no lo tiene)
        c_ofertado = columna_que_contiene(cols, "vno ofertado")
        c_adjudicado = columna_que_contiene(cols, "vno adjudicado")
        c_efectivo = columna_que_contiene(cols, "valor efectivo")
        c_precio = columna_que_contiene(cols, "precio de corte")
        c_tirea = columna_que_contiene(cols, "tirea")

        # La primera columna tiene la descripción; su encabezado es el nombre del grupo (ej. 'LECAPs')
        desc = tabla.columns[0]

        # Recorremos las filas de la tabla
        for _, r in tabla.iterrows():
            descripcion = str(r[desc])

            # Si la descripción no tiene ticker no es un instrumento (subtítulos, totales, etc.)
            ticker = TICKER.search(descripcion)
            if not ticker:
                continue

            # Vencimiento: lo sacamos del texto 'VENCIMIENTO dd DE mes DE aaaa' si está
            v = VENCIMIENTO.search(descripcion)
            if v:
                dia = int(v[1])
                mes = MESES.index(v[2].lower()) + 1
                anio = int(v[3])
                vencimiento = pd.Timestamp(anio, mes, dia).date()
            else:
                vencimiento = None

            # Moneda: si la circulación viene en 'USD ...' es dólar; si no, pesos
            if str(r[circ]).strip().startswith("USD"):
                moneda = "USD"
            else:
                moneda = "ARS"

            # Armamos la fila del instrumento y la agregamos a la lista
            fila = {
                "ticker": ticker[1],
                "descripcion": r[desc],
                "grupo": desc,
                "fecha": fecha,
                "vencimiento": vencimiento,
                "moneda": moneda,
                "vno_ofertado": numero_o_nan(r, c_ofertado),
                "vno_adjudicado": numero_o_nan(r, c_adjudicado),
                "ve_adjudicado": numero_o_nan(r, c_efectivo),
                "precio_corte": numero_o_nan(r, c_precio),
                "tirea": numero_o_nan(r, c_tirea),
                "vn_circulacion": a_numero(r[circ]),
                "url": url,
            }
            filas.append(fila)

    # Una fila por instrumento licitado
    return pd.DataFrame(filas)


def parsear_conversion(html, fecha, url):
    """Noticia de conversión (ej. LELINK D30O6): el ticker rescatado pierde el 'VNO RESCATADO TOTAL'
    y cada instrumento nuevo suma su 'VNO Adjudicado'. Devuelve ticker, delta_mm, fecha, url."""
    # Lista donde vamos juntando un diccionario por cada cambio de circulación
    filas = []

    for tabla in _tablas(html):

        # Diccionario {encabezado normalizado: encabezado original} para buscar columnas por texto
        cols = {}
        for c in tabla.columns:
            cols[_norm(c)] = c

        # Columna con lo rescatado (del instrumento viejo) y con lo adjudicado (de los nuevos)
        resc = columna_que_contiene(cols, "rescatado")
        adj = columna_que_contiene(cols, "adjudicado")

        # El ticker del instrumento rescatado está al final del encabezado de la columna 'rescatado'
        if resc:
            encabezado = re.sub(r"\(\*+\)", "", str(resc)).strip()
            viejo = re.search(r"([A-Z0-9]{4,6})$", encabezado)
        else:
            viejo = None

        # Si falta alguna de las dos cosas, esta tabla no es la de la conversión
        if adj is None or viejo is None:
            continue

        # El rescate viene de dos formas: una fila 'VNO RESCATADO TOTAL' (ej. D30O6) o solo el monto
        # en la fila de cada instrumento nuevo, sin total (ej. D31G6, D30N6). Si hay total usamos ese;
        # si no, sumamos lo rescatado fila por fila.
        total = None
        suma_filas = 0.0

        # Recorremos las filas de la tabla
        for _, r in tabla.iterrows():
            desc = str(r.iloc[0])
            nuevo = TICKER.search(desc)

            if "RESCATADO TOTAL" in desc.upper():
                total = a_numero(r[resc])
            elif nuevo:
                # Instrumento nuevo: suma lo adjudicado
                filas.append({"ticker": nuevo[1], "delta_mm": a_numero(r[adj]), "fecha": fecha, "url": url})
                rescatado = a_numero(r[resc])
                if pd.notna(rescatado):
                    suma_filas += rescatado

        # El instrumento viejo pierde lo rescatado
        if total is None:
            total = suma_filas
        filas.append({"ticker": viejo[1], "delta_mm": -total, "fecha": fecha, "url": url})

    # Una fila por cambio (con las columnas aunque no haya ninguno)
    return pd.DataFrame(filas, columns=["ticker", "delta_mm", "fecha", "url"])


def liquidacion(fecha):
    """Licitación + 2 días hábiles (solo fines de semana; ignora feriados)."""
    # Arrancamos en la fecha de la licitación, sin zona horaria
    d = pd.Timestamp(fecha).tz_localize(None)

    # Avanzamos de a un día hasta haber pasado 2 días de lunes a viernes
    habiles = 0
    while habiles < 2:
        d += pd.Timedelta(days=1)
        # weekday(): 0 = lunes ... 4 = viernes, 5 y 6 = fin de semana
        if d.weekday() < 5:
            habiles += 1

    return d.date()


def es_titulo_de_resultado(titulo) -> bool:
    """True si el título de la noticia empieza con 'Resultado' (licitaciones y conversiones)."""
    return _norm(titulo).startswith("resultado")


def es_titulo_de_licitacion(titulo) -> bool:
    """True si es un 'Resultado ...' que no es de una conversión."""
    return _norm(titulo).startswith("resultado") and "conversion" not in _norm(titulo)


def _noticias_posteriores(corte):
    """Resultados y conversiones publicados desde unos días antes del corte, de la más nueva a la más vieja.
    Devuelve (cambios, ultimo): cambios de circulación con liquidación posterior al corte y el último
    'VNO Total en Circulación' publicado por ticker (control)."""
    # Buscamos desde 10 días antes del corte, para no perder licitaciones que liquidan después del corte
    desde = (pd.Timestamp(corte) - pd.Timedelta(days=10)).date()
    lista = mecon.noticias("finanzas", paginas=10, desde=desde)

    # Nos quedamos solo con las noticias de resultados
    lista = lista[lista["titulo"].map(es_titulo_de_resultado)]

    # cambios: DataFrames con los cambios de circulación · ultimos: DataFrames con lo informado en cada licitación
    cambios = []
    ultimos = []

    for fecha, titulo, url in zip(lista["fecha"], lista["titulo"], lista["url"]):
        html = get_html(url)

        if "conversion" in _norm(titulo):
            # Conversión: ya viene con ticker y delta_mm
            c = parsear_conversion(html, fecha, url)
        else:
            # Licitación: guardamos todo para el control y el delta es el VNO adjudicado
            r = parsear_resultado(html, fecha, url)
            ultimos.append(r)
            if not r.empty:
                c = r.rename(columns={"vno_adjudicado": "delta_mm"})
                c = c[["ticker", "delta_mm", "fecha", "url"]]
            else:
                c = r

        # Solo cuenta si liquida después del corte (si no, ya está en el Excel)
        if not c.empty and liquidacion(fecha) > corte:
            cambios.append(c)

    # Juntamos todos los cambios en un único DataFrame
    if cambios:
        cambios = pd.concat(cambios, ignore_index=True)
    else:
        cambios = pd.DataFrame(columns=["ticker", "delta_mm"])

    # Juntamos lo informado en las licitaciones (sacando las que no tenían filas)
    if ultimos:
        no_vacios = []
        for u in ultimos:
            if not u.empty:
                no_vacios.append(u)
        ultimo = pd.concat(no_vacios, ignore_index=True)
    else:
        ultimo = pd.DataFrame()

    if not ultimo.empty:
        # Las noticias vienen de la más nueva a la más vieja: la primera aparición de cada ticker es la última informada
        ultimo = ultimo.drop_duplicates("ticker", keep="first")
        ultimo = ultimo[["ticker", "vn_circulacion", "fecha"]]
        ultimo = ultimo.rename(columns={"vn_circulacion": "circulacion_informada_mm", "fecha": "fecha_informada"})

    return cambios, ultimo


def historial_licitaciones(desde=None, paginas=10):
    """Todas las filas de las noticias 'Resultado de la licitación' (una por ticker y licitación).
    Las conversiones no traen columna de circulación y se saltean. Útil para precios de corte, TIREA, etc."""
    # Traemos las noticias de Finanzas y nos quedamos con los resultados que no son conversiones
    lista = mecon.noticias("finanzas", paginas=paginas, desde=desde)
    lista = lista[lista["titulo"].map(es_titulo_de_licitacion)]

    # Leemos cada noticia y guardamos las que tienen filas
    partes = []
    for f, u in zip(lista["fecha"], lista["url"]):
        parte = parsear_resultado(get_html(u), f, u)
        if not parte.empty:
            partes.append(parte)

    # Una fila por ticker y licitación (vacío si no hubo ninguna)
    if partes:
        return pd.concat(partes, ignore_index=True)
    return pd.DataFrame()


# ---------------------------------------------------------------- Excel de colocaciones (en memoria)

def fecha_archivo(nombre):
    """Nombre del archivo ('...coloc_31-10-2026.xlsx') -> tupla (año, mes, día)."""
    # Buscamos la fecha dd-mm-aaaa (o dd_mm_aa) en el nombre
    d, m, a = FECHA_ARCHIVO.search(nombre).groups()

    # Si el año viene con dos dígitos le sumamos 2000
    a = int(a)
    if a < 100:
        a = a + 2000

    return (a, int(m), int(d))


def ultimo_por_anio(urls:list) -> dict:
    """
    urls: list[<str>] con los urls de los excels de las colocaciones del tesoro (ver 1era parte de coloaciones).
    output: dict con los años con colocaciones activas como keys y el último url disponible de ese año como value.
    """

    #Definimos el diccionario
    elegidos = {}
    for u in urls:
        #buscamos el nombre del archivo al final del url
        nombre = u.rsplit("/", 1)[-1]
        #definimos una trupla con la fecha (año,mes,dia)
        f = fecha_archivo(nombre)
        #Nos fijamos is existe la key del año, y si existe nos fijamos si tiene un fecha mas reciente
        if f[0] not in elegidos or f > elegidos[f[0]][0]:
            #Asignamos
            elegidos[f[0]] = (f, u)
    #Ahora que tenemos el url mas nuevo para cada año podemos dejar el deccionario con el formato final
    for a in elegidos.keys():
        (_,u) = elegidos[a]
        elegidos[a] = u
    #Devolvemos el diccionario ordenado
    return dict(sorted(elegidos.items()))


def _fecha(x):
    """Serial de Excel, datetime o texto con 'dd-mm-aaaa' (se toma la última) -> date."""
    # Caso texto: buscamos todas las fechas dd-mm-aaaa y nos quedamos con la última
    if isinstance(x, str):
        fechas = fechas_en(x)
        # Recorremos de la última a la primera y devolvemos la última que sea una fecha real:
        # ahora que se aceptan más formatos ('31/4/2027', '3/31/2023') puede aparecer una combinación imposible
        for dia, mes, anio in reversed(fechas):
            # Si el año viene con dos dígitos le sumamos 2000
            anio = int(anio)
            if anio < 100:
                anio = anio + 2000
            try:
                return date(anio, int(mes), int(dia))
            except ValueError:                       # mes > 12, o día que no existe en ese mes
                continue
        if fechas:
            warnings.warn(f"Texto con forma de fecha pero no es una fecha válida (se ignora): {x!r}", stacklevel=2)
        return None

    # Celda vacía
    if pd.isna(x):
        return None

    # Caso número: es un serial de Excel (días desde el 30/12/1899)
    if isinstance(x, (int, float)):
        return pd.to_datetime(x, unit="D", origin="1899-12-30").date()

    # Caso fecha (datetime, Timestamp)
    return pd.Timestamp(x).date()


def es_encabezado(celda) -> bool:
    """True si la celda es el título de columna que marca el inicio de un bloque."""
    texto = _norm(celda)
    return texto.startswith("nombre del instrumento") or texto == "instrumento"


def buscar_columna(encabezados, clave):
    """Devuelve el índice de la primera columna cuyo encabezado contiene 'clave' (o None si no hay)."""
    for j in range(len(encabezados)):
        if clave in encabezados[j]:
            return j
    return None


def valor_celda(hoja_cruda, fila, columna):
    """Devuelve el contenido de la celda, o None si la columna no existe en este bloque."""
    if columna is None:
        return None
    return hoja_cruda.iat[fila, columna]


def clave_nombre(nombre):
    """Nombre de un instrumento -> clave canónica para reconocer que dos textos son el mismo instrumento.
    Ignora mayúsculas, tildes, espacios de más, la marca de reapertura '( R )', los '***' y el formato de la fecha:
    'LECER/$/CER/16-6-2023' y 'LECER /$/CER/16-06-2023 ( R )' dan la misma clave. None si no es texto."""
    if not isinstance(nombre, str):
        return None
    t = _norm(nombre)                                    # minúsculas, sin tildes, espacios colapsados
    t = re.sub(r"\(\s*r\s*\)", " ", t)                   # '( R )', '(R)', '( R)'
    t = t.replace("*", "")
    t = fechas_a_guiones(t)
    t = re.sub(r"\s*/\s*", "/", t)                       # 'LETRA /$BADLAR' == 'LETRA/$BADLAR'
    return re.sub(r"\s+", " ", t).strip().upper()


def ticker_de(nombre, ley=None, anio_archivo=None):
    """Nombre del instrumento -> ticker (None si no hay regla).
    - Excel 2020 (nombres largos, 'BONO REP. ARGENTINA USD STEP UP 2030'): reglas de tickers.py, que usan la ley.
    - Resto de los años (formato 'TIPO/moneda/.../dd-mm-aaaa'): reglas de aux_tesoro.py.
    """
    # Fechas siempre como dd-mm-aaaa (los Excel mezclan '16-6-2023', '30/10/2026', '31-05-27')
    nombre = fechas_a_guiones(nombre)

    # Instrumentos que no cotizan: devuelven una etiqueta ("Sin ticker/Resolución XX") en lugar de un ticker
    if clave_nombre(nombre).lower() in aux_tesoro.SIN_TICKER:
        return aux_tesoro.SIN_TICKER[clave_nombre(nombre).lower()]

    # 2020 es un caso especial; también usamos tickers.py si el nombre no tiene el formato con barras
    if anio_archivo == 2020 or "/" not in nombre:
        return ticker_2020(nombre, ley)

    # Vencimiento: la última fecha del nombre
    fechas = fechas_en(nombre)
    if not fechas:
        return None
    dia, mes, anio = fechas[-1]
    if not 1 <= int(mes) <= 12:
        return None
    if len(anio) == 2:
        anio = "20" + anio

    # aux_tesoro espera el mes escrito ('julio') y el año con 4 dígitos
    return aux_tesoro.ticker(dia, MESES[int(mes) - 1], anio, nombre)


def sin_estilos_con_nombre(contenido):
    """Saca los 'estilos con nombre' de un .xlsx (bytes) y devuelve el .xlsx resultante (bytes).
    Los Excel 2022-2024 traen ~51.000 estilos con nombre basura y openpyxl tarda ~90 s en abrir cada uno.
    No cambia los datos: se mantienen los formatos de celda (cellXfs), que es lo que usa openpyxl para reconocer fechas.
    """
    entrada = zipfile.ZipFile(BytesIO(contenido))
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for item in entrada.infolist():
            datos = entrada.read(item.filename)
            if item.filename == "xl/styles.xml":
                s = datos.decode("utf-8")
                # Dejamos un único estilo con nombre ('Normal')
                s = re.sub(r"<cellStyleXfs\b.*?</cellStyleXfs>",
                           '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>',
                           s, flags=re.S)
                s = re.sub(r"<cellStyles\b.*?</cellStyles>",
                           '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>',
                           s, flags=re.S)
                # Los formatos de celda apuntaban a esos estilos: los apuntamos todos a 'Normal'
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
    # Lista donde vamos juntando un diccionario por cada operación
    filas = []

    # Leemos todas las hojas del Excel sin encabezado: {nombre_hoja: DataFrame crudo}
    hojas = pd.read_excel(BytesIO(sin_estilos_con_nombre(contenido)), sheet_name=None, header=None)

  
    for hoja, crudo in hojas.items():

        #HOJAS es el diccionario que clasifica las hojas según el contendio
        #Las hojas que no nos interesan no están no están en el diccionario
        #Si la hoja no nos importa HOJAS.get(nombre_normalizado) = None

        # Normalizamos el nombre de la hoja (sin tildes, solo letras a-z) y vemos qué tipo de hoja es
        nombre_normalizado = re.sub(r"[^a-z]", "", _norm(hoja))
        tipo_hoja = HOJAS.get(nombre_normalizado)

        # Si no es una hoja que nos interese, pasamos a la siguiente
        if tipo_hoja is None:
            continue

        # Buscamos las filas de encabezado: cada una es el comienzo de un bloque de la hoja
        inicios = []
        for i in range(len(crudo)):
            if es_encabezado(crudo.iat[i, 0]):
                inicios.append(i)

        # Procesamos cada bloque
        for k in range(len(inicios)):
            #Inicio de el bloque (1era fila) sobre el que estamos trabajando 
            i = inicios[k]

            # El bloque termina donde empieza el siguiente (o al final de la hoja si es el último)
            if k + 1 < len(inicios):
                fin = inicios[k + 1]
            else:
                fin = len(crudo)

            # Encabezados de este bloque (valor de fila i), normalizados 
            encabezados = []
            for celda in crudo.iloc[i]:
                encabezados.append(_norm(celda))

            # Posición (índice de columna) de cada dato que buscamos
            c_vn = buscar_columna(encabezados, "valor nominal")
            c_venc = buscar_columna(encabezados, "vencimiento")
            c_fc = buscar_columna(encabezados, "fecha colocacion")
            c_mon = buscar_columna(encabezados, "moneda de origen")
            c_am = buscar_columna(encabezados, "amortizacion")
            c_ley = buscar_columna(encabezados, "legislacion")
            c_binst = buscar_columna(encabezados, "instrumento a dar de baja")
            c_bvn = buscar_columna(encabezados, "valor a dar de baja")

            # Sin columna de valor nominal no hay nada que leer en este bloque
            if c_vn is None:
                continue

            # Recorremos las filas de datos del bloque (debajo del encabezado)
            for j in range(i + 1, fin):
                nombre = crudo.iat[j, 0]

                # Saltamos celdas vacías o que no son texto
                if not isinstance(nombre, str):
                    continue

                # Saltamos notas "(...)" y filas de totales
                if _norm(nombre).startswith(("(", "total")):
                    continue

                # Valor nominal: si no es un número, no es una operación
                vn = pd.to_numeric(crudo.iat[j, c_vn], errors="coerce")
                if pd.isna(vn):
                    continue

                # Instrumento a dar de baja (solo si es texto)
                baja = valor_celda(crudo, j, c_binst)
                if not isinstance(baja, str):
                    baja = None

                # Legislación (solo si es texto), la usamos para armar el ticker
                ley = valor_celda(crudo, j, c_ley)
                if not isinstance(ley, str):
                    ley = None

                # Ticker del instrumento colocado y del dado de baja
                ticker = ticker_de(nombre, ley, anio_archivo)
                if baja is not None:
                    baja_ticker = ticker_de(baja, anio_archivo=anio_archivo)
                else:
                    baja_ticker = None

                # Vencimiento: primero la columna; si no está, lo intentamos sacar del nombre
                vencimiento = _fecha(valor_celda(crudo, j, c_venc))
                venc_nombre = _fecha(nombre)
                if not vencimiento:
                    vencimiento = venc_nombre
                elif venc_nombre and abs((pd.Timestamp(vencimiento) - pd.Timestamp(venc_nombre)).days) > 7:
                    # El ticker sale de la fecha del nombre: si la columna dice otra cosa (error del Excel), mandan el nombre
                    warnings.warn(f"Vencimiento de la columna ({vencimiento}) distinto al del nombre ({venc_nombre}) en "
                                  f"'{nombre.strip()}': se usa el del nombre", stacklevel=2)
                    vencimiento = venc_nombre

                # Valor nominal dado de baja: 0.0 si el bloque no tiene esa columna
                if c_bvn is not None:
                    baja_vn = pd.to_numeric(crudo.iat[j, c_bvn], errors="coerce")
                else:
                    baja_vn = 0.0

                # Armamos la fila de la operación y la agregamos a la lista
                fila = {
                    "hoja": hoja,
                    "tipo_hoja": tipo_hoja,
                    "instrumento": nombre.strip(),
                    "ticker": ticker,
                    "vencimiento": vencimiento,
                    "fecha_colocacion": _fecha(valor_celda(crudo, j, c_fc)),
                    "vn_mm": vn,
                    "moneda_origen": valor_celda(crudo, j, c_mon),
                    "amortizacion": valor_celda(crudo, j, c_am),
                    "baja_instrumento": baja,
                    "baja_ticker": baja_ticker,
                    "baja_vn_mm": baja_vn,
                    "anio_archivo": anio_archivo,
                }
                filas.append(fila)

    # Una fila por operación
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
        #obtenemos el link al excel
        href = a["href"]
        #Formamos el url completo con la página del MECON
        url_completo = urljoin(INDICE,href)
        #Armamos la lista de urls completos con todos los excels
        urls.append(url_completo)

    #Nos fijamos cuales de los urls contienen la frase "coloc" en el nombre de su excel
    filtradas = []

    for u in urls:
        # Nos quedamos con el nombre del archivo (lo que está después de la última "/")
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

    # Guardamos la fecha de corte más reciente entre los archivos elegidos
    fecha_maxima = None

    for anio, url in elegidos.items():
        #Nos fijamos is anios = []/None o si anio \in anios
        if not anios or anio in anios:
            parte = leer_colocaciones(get_bytes(url),anio)
            #creamos la lista de dataframes de colocaciones
            partes.append(parte)

            # Nos quedamos con el nombre del archivo (lo que está después de la última "/")
            nombre_archivo = url.rsplit("/", 1)[-1]

            # Extraemos la fecha del nombre del archivo (tupla tipo (año, mes, día))
            fecha = fecha_archivo(nombre_archivo)

            # Actualizamos la máxima si es la primera o si esta es más reciente
            if fecha_maxima is None or fecha > fecha_maxima:
                fecha_maxima = fecha

    col = pd.concat(partes, ignore_index=True)

    # Convertimos la tupla (año, mes, día) en un objeto date y la guardamos como atributo
    if fecha_maxima is not None:
        col.attrs["corte"] = date(*fecha_maxima)

    return col


def amortiza_integra(amortizaciones) -> bool:
    """True si todos los textos de amortización (no vacíos) dicen 'íntegra' (amortiza todo al vencimiento)."""
    textos = amortizaciones.dropna().map(_norm)
    return bool(textos.str.contains("integra").all())


def circulacion_excel(col):
    """Una fila por instrumento: emitido, otras, bajas y circulación al corte del Excel.
    La clave es el ticker o, si no tiene, el nombre canónico (clave_nombre): así las variantes de escritura de un mismo
    instrumento ('( R )', '***', '16-6-2023' vs '16-06-2023') caen en una sola fila y las bajas se descuentan donde corresponde.

    Las bajas que no encuentran ningún instrumento emitido NO son filas (darían circulación negativa): se devuelven aparte en
    `resultado.attrs["bajas_sin_alta"]` como lista de dicts (clave, nombre tal cual figura en el Excel, ticker, monto;
    `pd.DataFrame(...)` la vuelve tabla). Si usás `anios`, es normal
    que aparezcan bajas de instrumentos emitidos en un año no cargado."""
    # Un ticker que reúne vencimientos muy distintos suele ser dos bonos distintos (ej.: la regla TX{año} no distingue dos BONCER
    # con cupón del mismo año). Sumarlos mezclaría bonos: a esos tickers los anulamos y cada bono queda con su nombre como clave.
    vencimientos = pd.to_datetime(col["vencimiento"], errors="coerce")
    por_ticker = vencimientos.groupby(col["ticker"])
    dispersion = (por_ticker.max() - por_ticker.min()).dt.days      # días entre el vencimiento más lejano y el más cercano
    ambiguos = sorted(dispersion[dispersion > 7].index)
    if ambiguos:
        warnings.warn("Ticker que junta vencimientos distintos (se anula y se usa el nombre como clave): " + ", ".join(
            f"{k} ({', '.join(sorted(str(v.date()) for v in vencimientos[col['ticker'] == k].dropna().unique()))})"
            for k in ambiguos), stacklevel=2)
        col = col.assign(ticker=col["ticker"].where(~col["ticker"].isin(ambiguos)),
                         baja_ticker=col["baja_ticker"].where(~col["baja_ticker"].isin(ambiguos)))

    # Clave de cada operación: el ticker, o el nombre canónico si no tiene ticker
    clave = col["ticker"].fillna(col["instrumento"].map(clave_nombre))
    # Lo mismo para el instrumento dado de baja
    clave_baja = col["baja_ticker"].fillna(col["baja_instrumento"].map(clave_nombre))
    col = col.assign(clave=clave, clave_baja=clave_baja)

    # Separamos las operaciones según el tipo de hoja
    alta = col[col["tipo_hoja"].isin(["colocacion", "canje"])]
    otras = col[col["tipo_hoja"] == "otras"]
    intra_sp = col[col["tipo_hoja"] == "isp"]
    # Operaciones que dan de baja algo (valor a dar de baja distinto de cero)
    baja = col[col["baja_vn_mm"].fillna(0) != 0]

    # Sumamos el VN por clave en cada grupo
    emitido = alta.groupby("clave")["vn_mm"].sum()
    otras_sumadas = otras.groupby("clave")["vn_mm"].sum()
    intra_sp_sumadas = intra_sp.groupby("clave")["vn_mm"].sum()
    # Las bajas se suman por la clave del instrumento que se da de baja
    bajas = baja.groupby("clave_baja")["baja_vn_mm"].sum().rename("bajas_mm")

    # Una fila por clave con todo lo anterior (0.0 donde no hubo operaciones)
    out = pd.DataFrame({"emitido_mm": emitido,
                        "otras_mm": otras_sumadas,
                        "intra_sp_mm": intra_sp_sumadas})
    # left: una baja cuya clave no existe entre las altas no crea una fila nueva
    out = out.join(bajas, how="left").fillna(0.0)
    out.index.name = "clave"

    # Bajas huérfanas: la clave del instrumento dado de baja no figura en ninguna operación del Excel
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

    # Datos descriptivos de cada instrumento: tomamos los de la colocación más reciente
    ordenado = col.sort_values("fecha_colocacion")
    meta = ordenado.groupby("clave").agg(
        instrumento=("instrumento", "last"),
        vencimiento=("vencimiento", "last"),
        moneda_origen=("moneda_origen", "last"),
        amortiza_al_vencimiento=("amortizacion", amortiza_integra),
        ticker=("ticker", "last"),
    )
    out = out.join(meta)

    # Si una clave tiene forma de ticker (aparece solo como instrumento dado de baja) la usamos como ticker
    claves = pd.Series(out.index, index=out.index)
    es_ticker = claves.str.fullmatch(r"[A-Z0-9]{4,6}")
    out["ticker"] = out["ticker"].fillna(claves.where(es_ticker))

    # Circulación al corte del Excel
    out["circulacion_excel_mm"] = out["emitido_mm"] + out["otras_mm"] - out["bajas_mm"]

    out = out.reset_index()
    # Se guarda como lista de dicts, no como DataFrame: pandas < 3 compara los attrs con '==' en concat/merge/print
    # y un DataFrame ahí tira "The truth value of a DataFrame is ambiguous". pd.DataFrame(...) lo reconstruye.
    out.attrs["bajas_sin_alta"] = huerfanas[cols_diag].to_dict("records")
    return out


def bajas_sin_alta(anios=None):
    """Bajas de canjes cuyo instrumento no aparece emitido en los Excel cargados (una fila por clave: nombre tal cual figura
    en el Excel, ticker, monto). Sirve para detectar claves que no se emparejan (el mismo instrumento escrito distinto en el
    alta y en la baja) o instrumentos anteriores a 2020."""
    registros = circulacion_excel(colocaciones(anios)).attrs["bajas_sin_alta"]
    return pd.DataFrame(registros, columns=["clave", "baja_instrumento", "baja_ticker", "bajas_mm", "operaciones"])


def estado_vencimiento(vencimiento, hoy=None):
    """'Vigente' si el vencimiento es hoy o posterior, 'Vencido' si ya pasó, None si no hay vencimiento."""
    if vencimiento is None or pd.isna(vencimiento):
        return None
    hoy = hoy or date.today()
    return "Vigente" if pd.Timestamp(vencimiento).date() >= hoy else "Vencido"


def instrumentos_sin_ticker(anios=None):
    """Instrumentos del Excel a los que tickers.py no pudo asignar ticker, con lo que mueven.
    Una fila por nombre de instrumento: instrumento, vencimiento, moneda_origen, emitido_mm, otras_mm, bajas_mm,
    circulacion_excel_mm. Sirve para saber qué reglas faltan en tickers.py."""
    # Circulación al corte por instrumento
    base = circulacion_excel(colocaciones(anios))

    # Nos quedamos con los que no tienen ticker
    sin = base[base["ticker"].isna()].copy()

    # Nombre a mostrar: el instrumento, si no la clave, y si no '(sin nombre)'
    nombre = sin["instrumento"].where(sin["instrumento"].notna(), sin["clave"])
    sin["instrumento"] = nombre.fillna("(sin nombre)")

    cols = ["instrumento", "vencimiento", "moneda_origen", "emitido_mm", "otras_mm", "bajas_mm", "circulacion_excel_mm"]
    return sin[cols].sort_values("vencimiento").reset_index(drop=True)


def circulacion_por_ticker(ticker=None, anios=None):
    """VN en circulación de un ticker (en millones de la moneda del instrumento), al día de hoy.

    circulacion_por_ticker("S29E7")  -> una fila
    circulacion_por_ticker()         -> una fila por instrumento
    Columnas: ticker, instrumento, vencimiento, estado, moneda_origen, emitido_mm, otras_mm, bajas_mm, posterior_mm,
    circulacion_calculada_mm, amortiza_al_vencimiento, corte_excel, circulacion_informada_mm, fecha_informada (lo publicado por el Ministerio, de control).
    `estado` es "Vigente" o "Vencido" según el vencimiento vs. hoy. Un instrumento Vencido conserva en `circulacion_calculada_mm`
    lo que había al vencimiento (emitido neto de canjes): no se lleva a cero, así se ve cuánto quedaba al vencer.
    Las bajas de canjes que no encuentran su instrumento no son filas: están en `resultado.attrs["bajas_sin_alta"]`.
    El Excel se descarga y se lee en memoria; las noticias completan lo posterior a su corte."""
    # Normalizamos el ticker pedido (sin espacios y en mayúsculas)
    if ticker:
        ticker = ticker.strip().upper()
    else:
        ticker = None

    # Leemos los Excel y calculamos la circulación al corte
    col = colocaciones(anios)
    corte = col.attrs["corte"]
    base = circulacion_excel(col)

    # Si pidieron un ticker que no está en los Excel, avisamos
    if ticker and ticker not in set(base["ticker"].dropna()):
        raise ValueError(f"{ticker} no figura en los Excel de colocaciones. Si el instrumento es de un año "
                         "que no se cargó, probá sin `anios`; si no, puede faltar una regla en tickers.py.")

    # Cambios posteriores al corte (licitaciones y conversiones) y lo último informado por el Ministerio
    cambios, ultimo = _noticias_posteriores(corte)

    # Sumamos los cambios posteriores por ticker
    if not cambios.empty:
        posterior = cambios.groupby("ticker")["delta_mm"].sum().rename("posterior_mm")
    else:
        posterior = None

    # Si pidieron un ticker nos quedamos solo con esa fila
    if ticker:
        out = base[base["ticker"] == ticker]
    else:
        out = base

    # Agregamos los cambios posteriores (0.0 si no hubo)
    if posterior is not None:
        out = out.merge(posterior, how="left", left_on="ticker", right_index=True)
    else:
        out = out.assign(posterior_mm=0.0)
    out["posterior_mm"] = out["posterior_mm"].fillna(0.0)

    # Circulación de hoy = la del Excel + lo posterior al corte
    out["circulacion_calculada_mm"] = out["circulacion_excel_mm"] + out["posterior_mm"]
    out["corte_excel"] = corte
    out["estado"] = out["vencimiento"].map(estado_vencimiento)

    # Agregamos lo informado por el Ministerio, de control
    if len(ultimo):
        out = out.merge(ultimo, how="left", on="ticker")
    else:
        out = out.assign(circulacion_informada_mm=float("nan"), fecha_informada=pd.NaT)

    cols = ["ticker", "instrumento", "vencimiento", "estado", "moneda_origen", "emitido_mm", "otras_mm", "bajas_mm",
            "posterior_mm", "circulacion_calculada_mm", "amortiza_al_vencimiento", "corte_excel", "circulacion_informada_mm",
            "fecha_informada"]
    resultado = out[cols].sort_values("vencimiento").reset_index(drop=True)
    resultado.attrs["bajas_sin_alta"] = base.attrs.get("bajas_sin_alta")
    return resultado
