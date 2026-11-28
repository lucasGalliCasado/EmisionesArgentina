from pathlib import Path
from mercado_ar.tickers import ticker, motivo_sin_ticker
from mercado_ar.tesoro import ticker_de

CASOS = []
for linea in (Path(__file__).parent / "fixtures" / "nombre_a_ticker.txt").read_text(encoding="utf-8").splitlines():
    if " es " in linea:
        nombre, esperado = linea.rsplit(" es ", 1)
        esperado = esperado.rstrip(".")
        CASOS.append((nombre, None if esperado == "SIN TICKER CONFIRMADO" else esperado))

# Nombres REALES de los Excel 2021-2026 que difieren de los ejemplos (mismo instrumento, otra redacción)
VARIANTES = {
    "BONAR/U$S/29-10-2027": "AO27",
    "BONTE/U$S/15-12-2028 - Paga en pesos": "TZVD8",
    "BONTE/U$S/15-12-2028- Paga en pesos": "TZVD8",
    "BONTE/U$S/30-06-2027 - Paga en pesos": "TZV27",
    "BONTE/U$S/30-06-2028 - Paga en pesos": "TZV28",
    "LELINK/U$D/30-10-2026 - Paga en pesos": "D30O6",
    "BONCAP TASA DUAL /$/15-12-2026": "TTD26",
    "BONTE BADLAR 0,70 /$/23-11-2027": "TB27",
    "BONTE/$/43,25%/23-05-2027": "TY27P",
    "BONO/$/TAMAR+5,4%/30-07-2027": "TML27",
    "BONCER/$/2,00+CER/09-11-2026": "TX26",
    "BONCER/$/2,25+CER/09-11-2028": "TX28",
    "BONCER/$/2,5+CER/30-11-2031": "TX31",
    "BONCER DUAL/$/CER o TAMAR+3%/14-12-2029": "TXMD9",
    "BONCER DUAL/$/o TAMAR+3/29-06-2029": "TXMJ9",
    "BONCER DUAL/$/CER o TAMAR+4/30-06-2028": "TXMJ8",
    "BONCAP/$/TAMAR 6%/31-08-2027": "TMG27",
    "BONCER/$/TASA CERO/31-05-27": "TZXY7",       # Excel 2025: año con 2 dígitos
    "BONCER/$/TASA CERO/31-05-2027": "TZXY7",
    "BONCER/$/TASA CERO/30-04-2027": "TZXA7",
    "BONCER/$/TASA CERO/30-06-2027": "TZX27",
    "BONCER/$/TASA CERO/15-12-2026": "TZXD6",
    "LETRA/U$S/BCRA/07-01-2031": None,            # letras intransferibles al BCRA: sin ticker
    "LETRA/U$S/VARIOS/19-02-2027": None,
}


def test_todos_los_ejemplos():
    fallas = [(n, e, ticker(n)) for n, e in CASOS if ticker(n) != e]
    assert not fallas, "\n".join(f"{n}  esperado={e}  obtenido={o}" for n, e, o in fallas)


def test_variantes_reales_de_los_excel():
    fallas = [(n, e, ticker(n)) for n, e in VARIANTES.items() if ticker(n) != e]
    assert not fallas, "\n".join(f"{n}  esperado={e}  obtenido={o}" for n, e, o in fallas)


def test_ticker_de_es_tickers_ticker():
    """tesoro.ticker_de quedó como alias de tickers.ticker (un solo motor de reglas)."""
    for n, _ in CASOS + list(VARIANTES.items()):
        assert ticker_de(n, anio_archivo=2026) == ticker(n) == ticker_de(n, anio_archivo=2020)


def test_reglas_de_los_excel_2021_en_adelante():
    """Nombres reales en los que el viejo tickers.py se equivocaba y las reglas de tesoro (las que quedaron) acertaban."""
    assert ticker("LECAP/$/TAMAR+4%/30-04-2026") == "M30A6"
    assert ticker("BONTE/U$S/0%/30-06-2025 - Paga en pesos") == "TZV25"
    assert ticker("BONTE TASA DUAL /$/15-12-2026  - Paga en pesos") == "TTD26"
    assert ticker("BONCER/$/CER/15-12-2026") == "TZXD6"
    assert ticker("BONCER/$/4,25%+CER/14-2-2025") == "T2X5"


def test_motivo_sin_ticker():
    assert motivo_sin_ticker("LECAP/$/29-01-2027") is None
    assert motivo_sin_ticker("LETRA/U$S/BCRA/07-01-2031") == "No cotiza"
    assert motivo_sin_ticker("LETRA/U$S/VARIOS/19-02-2027") == "No cotiza"
    assert motivo_sin_ticker("BONTE/$/BADLAR/Decr.458-2021/05-07-2030") == "Resolución 31-2021"
    assert motivo_sin_ticker("Bono del Tesoro Nacional  5-7-30") == "Resolución 31-2021"
    assert motivo_sin_ticker("BONAR DUAL 2036/U$S/29-09-2036") == "DNU 164-2023"
    assert motivo_sin_ticker("LETRA/CER/VTO 15-03-2022") == "Sin regla"


def test_ley_distingue_globales_de_bonares():
    assert ticker("BONO REP. ARGENTINA USD STEP UP 2030", ley="EXT") == "GD30"
    assert ticker("BONO REP. ARGENTINA USD STEP UP 2030", ley="ARG") == "AL30"
    assert ticker("BONO REP. ARGENTINA USD STEP UP 2038", ley="ARG") == "AE38"
    assert ticker("BONO REP. ARGENTINA EUR STEP UP 2030", ley="EXT") == "GE30"
    assert ticker("BONO REP ARGENTINA USD 1% 2029", ley="EXT") == "GD29"


def test_cantidad_de_ejemplos():
    assert len(CASOS) == 78
