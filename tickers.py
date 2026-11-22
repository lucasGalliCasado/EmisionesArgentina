"""Del nombre de un instrumento del Tesoro (como figura en los Excel de colocaciones) a su ticker.

Las reglas salen de los ejemplos de Lucas (tests/fixtures/nombre_a_ticker.txt) y de los nombres reales
de los Excel 2020-2026. Devuelve None cuando no hay regla o el ticker no está confirmado.
Las reglas marcadas "inferida" salen de pocos ejemplos: revisarlas cuando aparezca un caso nuevo."""
import re
import unicodedata
from datetime import date

MES = {1: "E", 2: "F", 3: "M", 4: "A", 5: "Y", 6: "J", 7: "L", 8: "G", 9: "S", 10: "O", 11: "N", 12: "D"}
MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE",
         "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
from ._util import fechas_en   # fechas del nombre: mes de 1 o 2 dígitos, guion o barra, año de 2 o 4 dígitos
# BONTE en pesos a tasa fija: la "P" final no sigue una regla visible (TO26 no la lleva): se listan a mano.
EXCEPCIONES = {date(2027, 5, 23): "TY27P", date(2030, 5, 30): "TY30P", date(2026, 12, 22): "TD26P"}


def _norm(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().upper()


def _tz(prefijo, mes, año) -> str:
    """Bonos cero cupón (TZX CER, TZV dólar): junio va sin letra de mes ('TZX27'), el resto con ('TZXD6')."""
    return f"{prefijo}{año % 100:02d}" if mes == 6 else f"{prefijo}{MES[mes]}{año % 10}"


def _slash(t) -> str | None:
    """Formato del Excel: TIPO/moneda/tasa.../dd-mm-aaaa (puede traer notas al final: '- Paga en pesos')."""
    fechas = fechas_en(t)
    if not fechas:
        return None
    d, mes, año = (int(x) for x in fechas[-1])
    if año < 100:
        año += 2000
    try:
        date(año, mes, d)                       # fecha imposible ('31-04-2026', mes 13): sin ticker en vez de romper
    except ValueError:
        return None
    tipo, resto = t.split("/")[0].strip(), "/".join(t.split("/")[1:])
    DD, L, yy, y1 = f"{d:02d}", MES[mes], f"{año % 100:02d}", str(año % 10)
    if tipo in ("LECAP", "LECER", "LELINK"):
        return {"LECAP": "S", "LECER": "X", "LELINK": "D"}[tipo] + f"{DD}{L}{y1}"
    if tipo.startswith("BONCAP") or tipo == "BONO":                   # 'BONO/$/TAMAR+5,4%' es un BONCAP TAMAR
        if "DUAL" in tipo:
            return f"TT{L}{yy}"                                       # inferida (1 ejemplo)
        if "TAMAR" in resto:
            return f"TM{L}{yy}"
        return f"T{DD}{L}{y1}" if tipo.startswith("BONCAP") else None
    if tipo.startswith("BONCER DUAL"):
        return f"TXM{L}{y1}"
    if tipo.startswith("BONCER"):
        return _tz("TZX", mes, año) if "CERO" in resto else f"TX{yy}"  # TX: con cupón (inferida)
    if tipo.startswith("BONTE") and "DUAL" in tipo:
        return f"TMV{L}{y1}"                                          # inferida (1 ejemplo)
    if tipo in ("BONTE", "BONAR") and "U$" in resto:
        return f"A{L}{yy}" if tipo == "BONAR" or re.search(r"\d%", resto) else _tz("TZV", mes, año)
    if tipo.startswith("BONTE"):
        if date(año, mes, d) in EXCEPCIONES:
            return EXCEPCIONES[date(año, mes, d)]
        if "BADLAR" in t:
            return None if "DECR" in t else f"TB{yy}"                 # los de decreto: sin ticker confirmado
        return f"T{L}{yy}"                                            # tasa fija (inferida: TO26)
    return None                                                       # ej. BONAR DUAL 2036: sin ticker confirmado


def _largo(t, ley=None) -> str | None:
    """Nombres largos (Excel 2020, estructura financiera, planillas): se reconocen por frase.
    ley: 'ARG' o 'EXT' (columna 'Legislación' del Excel 2020), distingue AL30 de GD30."""
    m = re.search(r"AJUSTE POR C\.E\.R\. ([\d,\.]+) ?% VTO\.? (\d{1,2}) DE (\w+) DE (\d{4})", t)
    if m:
        mes, año = MESES.index(m[3]) + 1, int(m[4])
        return _tz("TZX", mes, año) if float(m[1].replace(",", ".")) == 0 else f"TX{año % 100:02d}"
    m = re.search(r"TASA FIJA VENCIMIENTO (\d{1,2}) DE (\w+) DE (\d{4})", t)
    if m:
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
        if m[1] or _norm(ley or "") == "EXT":                         # ley extranjera: Globales
            return ("GD" if moneda == "USD" else "GE") + f"{yy:02d}"
        if moneda == "USD":                                           # ley local (si no se sabe la ley, se asume local)
            return ("AE" if yy == 38 else "AL") + f"{yy:02d}"         # AE38 es la excepción conocida
    return None


def ticker(nombre, ley=None) -> str | None:
    """'LECAP/$/29-01-2027' -> 'S29E7'. None si no hay regla o el ticker no está confirmado."""
    t = _norm(nombre)
    return _slash(t) if "/" in t else _largo(t, ley)
