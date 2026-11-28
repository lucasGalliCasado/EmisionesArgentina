"""Del nombre de un instrumento del Tesoro (como figura en los Excel de colocaciones) a su ticker.

Un solo punto de entrada: `ticker(nombre, ley=None)`. Reconoce dos formatos:
  - con barras, el de los Excel 2021 en adelante: 'TIPO/moneda/tasa.../dd-mm-aaaa' (ver `_ticker_barras`);
  - nombres largos, los del Excel 2020: 'BONO REP. ARGENTINA USD STEP UP 2030' (ver `_ticker_largo`).

Si el instrumento no tiene ticker (no cotiza, o no hay regla confirmada) devuelve None; el motivo lo da
`motivo_sin_ticker(nombre)`. Preferimos None a un ticker inventado.

Las reglas salen de los ejemplos de tests/fixtures/nombre_a_ticker.txt y de los nombres reales de los Excel 2020-2026.
Las marcadas "inferida" salen de pocos ejemplos: revisarlas cuando aparezca un caso nuevo."""
import re
import unicodedata
from ._util import fechas_en, fechas_a_guiones

# Letra del mes en los tickers
MES = {1: "E", 2: "F", 3: "M", 4: "A", 5: "Y", 6: "J", 7: "L", 8: "G", 9: "S", 10: "O", 11: "N", 12: "D"}
MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE",
         "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]

# Casos que no siguen ninguna regla (clave_nombre en minúsculas -> ticker)
CASOS_ESPECIALES = {
    "bonte/$/badlar/decr.809-2021/22-12-2026": "TD26P",  # Resolución Conjunta SF y SH 54/2021
    # Tickers BYMA (no derivables de la fecha: el número refleja el orden de emisión)
    "bonar dual/u$s/3,25%/31-01-2025": "TDE25",    # Bono Dual ene-2025 (RC 29/2023)
    "boncer/$/4,25%+cer/14-02-2025": "T2X5",       # BONCER feb-2025
    "boncer-bts/$/4,25%+cer/23-05-2025": "T4X5",   # Bono Temático Sostenible social may-2025
    "boncer/$/4,5%+cer/18-06-2025": "T3X5",        # BONCER jun-2025
    "boncer/$/1,80+cer/09-11-2025": "TX25",        # BONCER nov-2025
}

# Instrumentos que no cotizan en el mercado secundario (colocación directa / tenencia del sector público).
# Clave: clave_nombre en minúsculas; valor: la norma que los crea (es el motivo de que no tengan ticker).
# Las distintas grafías de un mismo bono comparten norma, y tesoro las suma juntas (ver `grupo_sin_ticker`).
SIN_TICKER = {
    "bonte/$/badlar/decr.458-2021/05-07-2030": "Resolución 31-2021",   # Res. Conjunta 31/2021: intransferible, sin cotización
    "bono del tesoro nacional 05-07-2030":     "Resolución 31-2021",   # mismo bono, otra grafía del nombre
    "bono del tesoro nacional 17-08-2031":     "Resolución 35-2021",   # Res. Conjunta 35/2021: suscripción directa Banco Nación
    "bonar dual 2036/u$s/29-09-2036":          "DNU 164-2023",         # canje del sector público (DNU 164/2023)
}

# Palabras que marcan letras que no cotizan (intransferibles al BCRA, colocaciones a varios organismos, LEFI)
NO_COTIZA = ("bcra", "varios", "lefi")


# ---------------------------------------------------------------- utilidades

def _norm(texto) -> str:
    """Minúsculas, sin acentos y con los espacios colapsados."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def clave_nombre(nombre) -> str | None:
    """Nombre de un instrumento -> clave canónica para reconocer que dos textos son el mismo instrumento.
    Ignora mayúsculas, tildes, espacios de más, la marca de reapertura '( R )', los '***' y el formato de la fecha:
    'LECER/$/CER/16-6-2023' y 'LECER /$/CER/16-06-2023 ( R )' dan la misma clave. None si no es texto."""
    if not isinstance(nombre, str):
        return None
    t = _norm(nombre)
    t = re.sub(r"\(\s*r\s*\)", " ", t)                   # '( R )', '(R)', '( R)'
    t = t.replace("*", "")
    t = fechas_a_guiones(t)
    t = re.sub(r"\s*/\s*", "/", t)                       # 'LETRA /$BADLAR' == 'LETRA/$BADLAR'
    return re.sub(r"\s+", " ", t).strip().upper()


def _clave_min(nombre) -> str:
    return (clave_nombre(nombre) or "").lower()


def grupo_sin_ticker(nombre) -> str | None:
    """Clave común para las grafías de un instrumento de SIN_TICKER ('SIN TICKER: Resolución 31-2021'), o None.
    tesoro la usa como clave de suma en lugar del nombre, para que las dos grafías de un mismo bono no queden separadas."""
    norma = SIN_TICKER.get(_clave_min(nombre))
    return f"SIN TICKER: {norma}" if norma else None


def motivo_sin_ticker(nombre, ley=None) -> str | None:
    """Por qué `ticker(nombre)` es None. None si el instrumento tiene ticker.
      - la norma que lo crea, para los de SIN_TICKER ('Resolución 31-2021');
      - 'No cotiza' para las letras intransferibles al BCRA, a varios organismos y las LEFI;
      - 'Sin regla' si no hay regla confirmada para ese nombre."""
    if not isinstance(nombre, str):
        return None
    if ticker(nombre, ley) is not None:
        return None
    norma = SIN_TICKER.get(_clave_min(nombre))
    if norma:
        return norma
    if "/" in nombre and any(p in _norm(nombre) for p in NO_COTIZA):
        return "No cotiza"
    return "Sin regla"


# ---------------------------------------------------------------- punto de entrada

def ticker(nombre, ley=None) -> str | None:
    """'LECAP/$/29-01-2027' -> 'S29E7'. None si el instrumento no tiene ticker (ver motivo_sin_ticker).
    ley: 'ARG' o 'EXT' (columna 'Legislación' del Excel 2020), distingue AL30 de GD30 en los nombres largos."""
    if not isinstance(nombre, str):
        return None

    # Fechas siempre como dd-mm-aaaa (los Excel mezclan '16-6-2023', '30/10/2026', '31-05-27'): las barras de una
    # fecha romperían el corte del nombre por '/'
    nombre = fechas_a_guiones(nombre)

    if _clave_min(nombre) in SIN_TICKER:
        return None

    if "/" not in nombre:
        return _ticker_largo(_norm(nombre).upper(), ley)

    # Vencimiento: la última fecha del nombre (y tiene que ser una fecha posible)
    fechas = fechas_en(nombre)
    if not fechas:
        return None
    dia, mes, anio = (int(x) for x in fechas[-1])
    if anio < 100:
        anio += 2000
    if not 1 <= mes <= 12 or not 1 <= dia <= _dias_del_mes(mes, anio):
        return None
    return _ticker_barras(dia, mes, anio, nombre)


def _dias_del_mes(mes, anio) -> int:
    if mes == 2:
        return 29 if anio % 4 == 0 and (anio % 100 != 0 or anio % 400 == 0) else 28
    return 30 if mes in (4, 6, 9, 11) else 31


# ---------------------------------------------------------------- formato con barras (Excel 2021 en adelante)

def indexadores(cuerpo: str) -> list[str]:
    """Letras de los indexadores que aparecen en el cuerpo del nombre, en el orden en que aparecen.
    x = CER, m = TAMAR, b = BADLAR, v = dollar linked."""
    posiciones = []
    cuerpo = cuerpo.replace("cero", "")      # "tasa cero" contiene "cer"
    if "cer" in cuerpo:
        posiciones.append((cuerpo.find("cer"), "x"))
    if "tamar" in cuerpo:
        posiciones.append((cuerpo.find("tamar"), "m"))
    if "badlar" in cuerpo:
        posiciones.append((cuerpo.find("badlar"), "b"))
    for palabra in ["dlk", "link", "paga en pesos"]:
        if palabra in cuerpo:
            posiciones.append((cuerpo.find(palabra), "v"))
            break
    posiciones.sort()
    return [letra for pos, letra in posiciones]


def _ticker_barras(dia: int, mes: int, anio: int, nombre: str) -> str | None:
    """Ticker de un nombre 'TIPO/moneda/cuerpo/dd-mm-aaaa' con vencimiento dia/mes/anio (ya validado)."""
    nombre = re.sub(r"\s+", " ", nombre.lower()).strip()

    if _clave_min(nombre) in CASOS_ESPECIALES:
        return CASOS_ESPECIALES[_clave_min(nombre)]

    # Letras que no cotizan en el mercado secundario
    if any(p in nombre for p in NO_COTIZA):
        return None

    # Partimos el nombre: tipo / moneda / cuerpo / fecha
    partes = nombre.split("/")
    tipo = partes[0]
    moneda = partes[1]

    # Formato viejo (2021-23): el segundo campo no es una moneda ('LETRA/CER/..', 'LETRA/VAR 3%/..', 'BONCER/1,1%/VTO ..',
    # 'Bonte 2021/DLK/..'). No hay regla confirmada para esos nombres: preferimos sin ticker a uno inventado.
    if not re.fullmatch(r"\$|u\$[a-z]", moneda.strip()):
        return None
    cuerpo = " ".join(partes[2:])
    cuerpo = re.sub(r"\d{1,2}-\d{1,2}-\d{2,4}", " ", cuerpo)   # sacamos la fecha

    dd = f"{dia:02d}"
    letra = MES[mes].lower()
    a1 = str(anio)[-1]        # último dígito del año
    a2 = str(anio)[2:4]       # dos últimos dígitos

    # Indexadores: el tipo a veces ya dice el indexador ('boncer', 'lelink', 'bonte badlar 0,70'), por eso lo incluimos
    indices = indexadores(tipo + " " + cuerpo)

    # Los BONTE en dólares sin cupón son dollar linked aunque el nombre no diga 'paga en pesos' (TZV)
    if "bonte" in tipo and moneda.startswith("u$") and "%" not in cuerpo and "v" not in indices:
        indices.append("v")

    # Cupón: ignoramos los spreads (tamar+6%, tamar 6%) porque no son cupón
    sin_spread = re.sub(r"(tamar|badlar)\s*\+?\s*[\d,.]+\s*%?", " ", cuerpo)
    tasa = re.search(r"(\d+(?:[,.]\d+)?)\s*%", sin_spread) or re.search(r"(\d+(?:[,.]\d+)?)\s*\+\s*cer", sin_spread)
    if tasa:
        con_cupon = float(tasa.group(1).replace(",", ".")) > 0
    else:
        # un BONTE en pesos sin tasa en el nombre lo asumimos con cupón
        con_cupon = "bonte" in tipo and moneda == "$" and "dual" not in tipo

    es_dual = "dual" in tipo or " o " in " " + sin_spread + " "
    ajusta_capital = "x" in indices or "v" in indices
    dolar_duro = moneda.startswith("u$") and "v" not in indices

    # LEPASE (letra a tasa de política, 2021): no es una LECAP aunque empiece con 'le'; sin regla confirmada.
    # Con la regla de las LECAP quedaría S31M1 y se sumaría con la LETES del mismo vencimiento
    if tipo.startswith("lepase"):
        return None

    # LETRAS: lecap, lecer, lelink
    if tipo.startswith("le"):
        if indices == []:
            return ("s" + dd + letra + a1).upper()
        if indices == ["m"]:
            return ("m" + dd + letra + a1).upper()
        if indices == ["x"]:
            return ("x" + dd + letra + a1).upper()
        if indices == ["v"]:
            return ("d" + dd + letra + a1).upper()
        return None

    # BONOS en dólares (BONAR y similares). Los duales en dólares (BONAR DUAL 2036) no tienen ticker confirmado
    if dolar_duro:
        if es_dual:
            return None
        return ("a" + letra + a2).upper()

    # DUALES
    if es_dual:
        # Dos indexadores: t + indexadores (en el orden del nombre) + mes + último dígito del año (TXMD9)
        if len(indices) >= 2:
            return ("t" + "".join(indices) + letra + a1).upper()
        # Una pata a tasa fija: BONCAP y BONTE TASA DUAL -> tt + mes + año (TTD26, TTM26, TTJ26, TTS26); otro BONTE -> como el bono a tasa fija (TY27P)
        if "boncap" in tipo or ("bonte" in tipo and "dual" in tipo):
            return ("tt" + letra + a2).upper()
        if "bonte" in tipo:
            return ("t" + letra + a2 + "p").upper()
        return None

    # BADLAR: tb + año (TB27, TB31)
    if indices == ["b"]:
        return ("tb" + a2).upper()

    # Bonos con cupón
    if con_cupon:
        if "boncer" in tipo and indices == ["x"]:
            return ("tx" + a2).upper()
        if ajusta_capital:
            return ("t" + letra + a2).upper()
        return ("t" + letra + a2 + "p").upper()

    # Cupón cero / capitalizables
    if indices == []:
        return ("t" + dd + letra + a1).upper()

    if ajusta_capital and "m" not in indices and "b" not in indices:
        if letra == "j":
            return ("tz" + "".join(indices) + a2).upper()
        return ("tz" + "".join(indices) + letra + a1).upper()

    if len(indices) == 1:
        return ("t" + indices[0] + letra + a2).upper()

    return None


# ---------------------------------------------------------------- nombres largos (Excel 2020)

def _tz(prefijo, mes, anio) -> str:
    """Bonos cero cupón (TZX CER, TZV dólar): junio va sin letra de mes ('TZX27'), el resto con ('TZXD6')."""
    return f"{prefijo}{anio % 100:02d}" if mes == 6 else f"{prefijo}{MES[mes]}{anio % 10}"


def _ticker_largo(t, ley=None) -> str | None:
    """Nombres largos (Excel 2020, estructura financiera, planillas): se reconocen por frase. t viene en mayúsculas."""
    m = re.search(r"AJUSTE POR C\.E\.R\. ([\d,\.]+) ?% VTO\.? (\d{1,2}) DE (\w+) DE (\d{4})", t)
    if m and m[3] in MESES:
        mes, anio = MESES.index(m[3]) + 1, int(m[4])
        return _tz("TZX", mes, anio) if float(m[1].replace(",", ".")) == 0 else f"TX{anio % 100:02d}"
    m = re.search(r"TASA FIJA VENCIMIENTO (\d{1,2}) DE (\w+) DE (\d{4})", t)
    if m and m[2] in MESES:
        return f"T{MES[MESES.index(m[2]) + 1]}{int(m[3]) % 100:02d}"
    m = re.search(r"TASA BADLAR VTO (\w+) (\d{4})", t)
    if m:
        return f"TB{int(m[2]) % 100:02d}"
    m = re.match(r"BONCER [\d,\.]+ ?% \$ (\d{4})$", t)
    if m:
        return f"TX{int(m[1]) % 100:02d}"
    m = re.search(r"\(PR (\d+)\)", t)
    if m:
        return f"PR{m[1]}"
    m = re.match(r"BONO (GLOBAL )?REP\.? ARGENTINA (USD|EUR) .*?(\d{4})$", t)
    if m:
        yy, moneda = int(m[3]) % 100, m[2]
        if m[1] or _norm(ley or "") == "ext":                         # ley extranjera: Globales
            return ("GD" if moneda == "USD" else "GE") + f"{yy:02d}"
        if moneda == "USD":                                           # ley local (si no se sabe la ley, se asume local)
            return ("AE" if yy == 38 else "AL") + f"{yy:02d}"         # AE38 es la excepción conocida
    return None
