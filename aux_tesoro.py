import re

#Casos especiales que no siguen ninguna regla (nombre en minúsculas -> ticker)
CASOS_ESPECIALES = {
    "bonte/$/badlar/decr.809-2021/22-12-2026": "TD26P",  #Resolución Conjunta SF y SH 54/2021
    #Tickers BYMA/Rava (no derivables de la fecha: el número refleja el orden de emisión)
    "bonar dual/u$s/3,25%/31-01-2025": "TDE25",    #Bono Dual ene-2025 (RC 29/2023)
    "boncer/$/4,25%+cer/14-02-2025": "T2X5",       #BONCER feb-2025
    "boncer-bts/$/4,25%+cer/23-05-2025": "T4X5",   #Bono Temático Sostenible social may-2025
    "boncer/$/4,5%+cer/18-06-2025": "T3X5",        #BONCER jun-2025
    "boncer/$/1,80+cer/09-11-2025": "TX25",        #BONCER nov-2025
}

#Instrumentos que no cotizan en el mercado secundario (colocación directa / tenencia del sector público).
#Clave: nombre canónico (ver tesoro.clave_nombre, en minúsculas); valor: etiqueta que se usa en lugar del ticker.
SIN_TICKER = {
    "bonte/$/badlar/decr.458-2021/05-07-2030": "Sin ticker/Resolución 31-2021",   #Res. Conjunta 31/2021: intransferible, sin cotización
    "bono del tesoro nacional 05-07-2030":     "Sin ticker/Resolución 31-2021",   #mismo bono, otra grafía del nombre
    "bono del tesoro nacional 17-08-2031":     "Sin ticker/Resolución 35-2021",   #Res. Conjunta 35/2021: suscripción directa Banco Nación
    "bonar dual 2036/u$s/29-09-2036":          "Sin ticker/DNU 164-2023",         #canje del sector público (DNU 164/2023)
}

def letras_mes(mes:str) -> str:
    meses = {"enero":"e","febrero":"f","marzo":"m","abril":"a","mayo":"y","junio":"j",
             "julio":"l","agosto":"g","septiembre":"s","octubre":"o","noviembre":"n","diciembre":"d"}
    return meses[mes]


"""
La función indexadores recibe el cuerpo del nombre (lo que está entre el tipo y la fecha)
y devuelve las letras de los indexadores en el orden en que aparecen.
x = CER, m = TAMAR, b = BADLAR, v = dollar linked
"""
def indexadores(cuerpo:str) -> list[str]:
    posiciones = []
    cuerpo = cuerpo.replace("cero", "")      #"tasa cero" contiene "cer"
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


"""
La función ticker recibe el nombre de un instrumento junto con su vto. y construye el ticker.
Para el correcto funcionamiento el nombre del instrumento debe estar normalizado
"""
def ticker(dia:str,mes:str,año:str,nombre:str) -> str | None:

    nombre = re.sub(r"\s+", " ", nombre.lower()).strip()
    dia = dia.zfill(2)

    if nombre in CASOS_ESPECIALES:
        return CASOS_ESPECIALES[nombre]

    #Letras que no cotizan en el mercado secundario
    if "bcra" in nombre or "varios" in nombre or "lefi" in nombre:
        return "Sin ticker"

    #Partimos el nombre: tipo / moneda / cuerpo / fecha
    partes = nombre.split("/")
    tipo = partes[0]
    moneda = partes[1]

    #Formato viejo (2021-23): el segundo campo no es una moneda ('LETRA/CER/..', 'LETRA/VAR 3%/..', 'BONCER/1,1%/VTO ..',
    #'Bonte 2021/DLK/..'). No hay regla confirmada para esos nombres: preferimos sin ticker a uno inventado.
    if not re.fullmatch(r"\$|u\$[a-z]", moneda.strip()):
        return None
    cuerpo = " ".join(partes[2:])
    cuerpo = re.sub(r"\d{1,2}-\d{1,2}-\d{2,4}", " ", cuerpo)   #sacamos la fecha

    letra = letras_mes(mes)
    a1 = año[-1]      #último dígito del año
    a2 = año[2:4]     #dos últimos dígitos

    #Indexadores: el tipo a veces ya dice el indexador ('boncer', 'lelink', 'bonte badlar 0,70'), por eso lo incluimos
    indices = indexadores(tipo + " " + cuerpo)

    #Los BONTE en dólares sin cupón son dollar linked aunque el nombre no diga 'paga en pesos' (TZV)
    if "bonte" in tipo and moneda.startswith("u$") and "%" not in cuerpo and "v" not in indices:
        indices.append("v")

    #Cupón: ignoramos los spreads (tamar+6%, tamar 6%) porque no son cupón
    sin_spread = re.sub(r"(tamar|badlar)\s*\+?\s*[\d,.]+\s*%?", " ", cuerpo)
    tasa = re.search(r"(\d+(?:[,.]\d+)?)\s*%", sin_spread) or re.search(r"(\d+(?:[,.]\d+)?)\s*\+\s*cer", sin_spread)
    if tasa:
        con_cupon = float(tasa.group(1).replace(",", ".")) > 0
    else:
        #un BONTE en pesos sin tasa en el nombre lo asumimos con cupón
        con_cupon = "bonte" in tipo and moneda == "$" and "dual" not in tipo

    es_dual = "dual" in tipo or " o " in " " + sin_spread + " "
    ajusta_capital = "x" in indices or "v" in indices
    dolar_duro = moneda.startswith("u$") and "v" not in indices


    #LETRAS: lecap, lecer, lelink
    if tipo.startswith("le"):
        if indices == []:
            return ("s" + dia + letra + a1).upper()
        if indices == ["m"]:
            return ("m" + dia + letra + a1).upper()
        if indices == ["x"]:
            return ("x" + dia + letra + a1).upper()
        if indices == ["v"]:
            return ("d" + dia + letra + a1).upper()
        return None

    #BONOS en dólares (BONAR y similares). Los duales en dólares (BONAR DUAL 2036) no tienen ticker confirmado
    if dolar_duro:
        if es_dual:
            return None
        return ("a" + letra + a2).upper()

    #DUALES
    if es_dual:
        #Dos indexadores: t + indexadores (en el orden del nombre) + mes + último dígito del año (TXMD9)
        if len(indices) >= 2:
            return ("t" + "".join(indices) + letra + a1).upper()
        #Una pata a tasa fija: BONCAP y BONTE TASA DUAL -> tt + mes + año (TTD26, TTM26, TTJ26, TTS26); otro BONTE -> como el bono a tasa fija (TY27P)
        if "boncap" in tipo or ("bonte" in tipo and "dual" in tipo):
            return ("tt" + letra + a2).upper()
        if "bonte" in tipo:
            return ("t" + letra + a2 + "p").upper()
        return None

    #BADLAR: tb + año (TB27, TB31)
    if indices == ["b"]:
        return ("tb" + a2).upper()

    #Bonos con cupón
    if con_cupon:
        if "boncer" in tipo and indices == ["x"]:
            return ("tx" + a2).upper()
        if ajusta_capital:
            return ("t" + letra + a2).upper()
        return ("t" + letra + a2 + "p").upper()

    #Cupón cero / capitalizables
    if indices == []:
        return ("t" + dia + letra + a1).upper()

    if ajusta_capital and "m" not in indices and "b" not in indices:
        if letra == "j":
            return ("tz" + "".join(indices) + a2).upper()
        return ("tz" + "".join(indices) + letra + a1).upper()

    if len(indices) == 1:
        return ("t" + indices[0] + letra + a2).upper()

    return None