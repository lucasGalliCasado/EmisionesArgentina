"""Tests sin red. Los Excel y las noticias son SINTÉTICOS pero con la estructura real observada el 2026-10-22:
encabezado 'Instrumento  a dar de baja' con doble espacio, hoja 'Canjes - Conversiones' con dos bloques,
notas '(*) ...' con '/', fila 'Total', fechas como serial de Excel, noticias con tablas dentro de <article>."""
from datetime import date
from io import BytesIO
import pandas as pd
import pytest
from openpyxl import Workbook
from mercado_ar import tesoro, tickers

AR = "America/Argentina/Buenos_Aires"
H = ["Nombre del Instrumento", "Fecha de emisión", "Vencimiento", "Cupón", "Amortización", "Tipo Moneda (*)",
     "Moneda de Origen (**)", "Fecha colocación/ liquidación", "Valor Nominal", "Valor Efectivo"]


def serial(s):
    return (pd.Timestamp(s) - pd.Timestamp("1899-12-30")).days


def fila(nombre, venc, colocacion, vn, amort="Íntegra al vencimiento", mon="USD"):
    return [nombre, serial(colocacion), serial(venc), "Cero cupón", amort, "MONEDA NACIONAL", mon,
            serial(colocacion), vn, vn]


def xlsx_2026():
    """LELINK D30O6 emitido 1000 + 774 por canje (bajando 600 de D31A6 viejo) · una LECAP · un bono que amortiza."""
    wb = Workbook(); wb.active.title = "Portada"
    ws = wb.create_sheet("Letras"); ws.append(["Letras"]); ws.append([]); ws.append(H)
    ws.append(fila("LELINK/U$D/30-10-2026", "2026-10-30", "2026-05-05", 1000))
    ws.append(fila("LECAP/$/29-01-2027", "2027-01-29", "2026-07-10", 4000, mon="ARP"))
    ws.append(fila("LECAP/$/29-01-2027", "2027-01-29", "2026-08-12", 976, mon="ARP"))
    ws.append(["Total", None, None, None, None, None, None, None, 5976])
    ws.append(["(*) Refiere al tipo de moneda s/norma de emisión."])
    ws = wb.create_sheet("Bonos"); ws.append(["Bonos"]); ws.append([]); ws.append(H)
    ws.append(fila("BONAR/U$S/6%/31-10-2028", "2028-10-31", "2026-03-01", 500, amort="13 cuotas semestrales"))
    ws = wb.create_sheet("Letras ISP"); ws.append(["ISP"]); ws.append([]); ws.append(H)
    ws.append(fila("LECAP/$/29-01-2027", "2027-01-29", "2026-07-20", 200, mon="ARP"))
    ws = wb.create_sheet("Canjes - Conversiones")                       # con espacio, como en 2021
    ws.append(["Canje"]); ws.append([]); ws.append([]); ws.append(H)    # bloque Canjes vacío
    ws.append([]); ws.append([]); ws.append(["Conversiones"]); ws.append([])
    ws.append(H[:8] + ["Valor Nominal a entregar nuevos ", "Instrumento  a dar de baja", "Valor a dar de baja(***)"])
    ws.append(["LELINK/U$D/30-10-2026", serial("2026-07-21"), serial("2026-10-30"), "Cero cupón",
               "Íntegra al vencimiento", "MONEDA NACIONAL", "USD", serial("2026-07-23"), 774,
               "LELINK/U$D/30-07-2026", 600])
    ws = wb.create_sheet("Otras Operaciones"); ws.append(["Otras"]); ws.append([]); ws.append(H)
    ws.append(fila("LELINK/U$D/30-10-2026", "2026-10-30", "2026-06-01", 26))
    buf = BytesIO(); wb.save(buf)
    return buf.getvalue()


def xlsx_viejo():
    """Año anterior: emitió el LELINK que luego se dio de baja en el canje (D30L6, vence 30-07-2026)."""
    wb = Workbook(); wb.active.title = "Portada"
    ws = wb.create_sheet("Letras"); ws.append(["Letras"]); ws.append([]); ws.append(H)
    ws.append(fila("LELINK/U$D/30-07-2026", "2026-07-30", "2025-12-10", 900))
    buf = BytesIO(); wb.save(buf)
    return buf.getvalue()


RESULTADO = """<html><body><article>
<table><thead><tr><th></th><th>Resumen</th></tr></thead><tbody><tr><td>Ofertas</td><td>10</td></tr></tbody></table>
<table><thead><tr><th>INSTRUMENTO A TASA FIJA</th><th>VNO Ofertado (*)</th><th>VNO Adjudicado (*)</th>
<th>Valor Efectivo Adjudicado (*)</th><th>Precio de corte por cada VNO $ 1.000</th><th>TIREA</th>
<th>VNO Total en Circulación (*)</th></tr></thead><tbody>
<tr><td>LETRA DEL TESORO NACIONAL CAPITALIZABLE EN PESOS CON VENCIMIENTO 29 DE ENERO DE 2027 (S29E7 - reapertura)</td>
<td>$ 900</td><td>$ 700</td><td>$ 650</td><td>$ 1.041,92</td><td>27,47%</td><td>$ 6.000</td></tr></tbody></table>
</article></body></html>"""

CONVERSION = """<html><body><article><table><thead><tr>
<th>Detalle del Instrumento a ser suscriptos con LELINK D30O6</th><th>VNO Ofertado (*)</th><th>VNO Adjudicado (*)</th>
<th>Precio de corte por cada VNO USD 1.000</th><th>VNO a ser rescatado de la LELINK D30O6 (*)</th></tr></thead><tbody>
<tr><td>LETRA DEL TESORO NACIONAL VINCULADA AL DÓLAR ESTADOUNIDENSE CERO CUPÓN CON VENCIMIENTO 30 DE NOVIEMBRE DE 2026 (D30N6 - reapertura)</td>
<td>USD 2.829</td><td>USD 2.681</td><td>USD 992,07</td><td>USD 2.662</td></tr>
<tr><td>BONO DEL TESORO NACIONAL VINCULADO AL DÓLAR ESTADOUNIDENSE CERO CUPÓN CON VENCIMIENTO 30 DE JUNIO DE 2027 (TZV27 - reapertura)</td>
<td>USD 250</td><td>USD 206</td><td>USD 972,00</td><td>USD 201</td></tr>
<tr><td>VNO RESCATADO TOTAL D30O6</td><td></td><td></td><td></td><td>USD 863</td></tr>
</tbody></table></article></body></html>"""


def test_a_numero():
    assert tesoro.a_numero("$ 4.976.326") == 4976326.0
    assert tesoro.a_numero("1.041,92") == 1041.92
    assert tesoro.a_numero("27,47%") == 0.2747
    assert pd.isna(tesoro.a_numero("-")) and pd.isna(tesoro.a_numero(""))
    assert tesoro.a_numero("$ 1.042.888 (**)") == 1042888.0
    assert tesoro.a_numero("USD 946,46") == 946.46


def test_parsear_resultado():
    df = tesoro.parsear_resultado(RESULTADO, pd.Timestamp("2026-10-14", tz=AR), "http://x").set_index("ticker")
    assert df.loc["S29E7", "vn_circulacion"] == 6000 and df.loc["S29E7", "vno_adjudicado"] == 700
    assert df.loc["S29E7", "precio_corte"] == 1041.92 and df.loc["S29E7", "tirea"] == 0.2747
    assert df.loc["S29E7", "vencimiento"] == date(2027, 1, 29)


def test_parsear_conversion():
    df = tesoro.parsear_conversion(CONVERSION, pd.Timestamp("2026-10-20", tz=AR), "http://x").set_index("ticker")
    assert df.loc["D30N6", "delta_mm"] == 2681 and df.loc["TZV27", "delta_mm"] == 206
    assert df.loc["D30O6", "delta_mm"] == -863                      # el ticker rescatado resta el total


def test_liquidacion_son_dos_dias_habiles():
    assert tesoro.liquidacion(pd.Timestamp("2026-10-16", tz=AR)) == date(2026, 10, 20)   # viernes -> martes
    assert tesoro.liquidacion(pd.Timestamp("2026-10-20", tz=AR)) == date(2026, 10, 22)


def test_ultimo_por_anio():
    urls = ["https://x/colocaciones_30-09-26.xlsx", "https://x/colocaciones_31-08-26_preliminar.xlsx",
            "https://x/colocaciones_31-12-2025_0.xlsx", "https://x/coloc_31_12_2020_.xlsx",
            "https://x/colocaciones_31-12-2022_2_1.xlsx"]
    r = tesoro.ultimo_por_anio(urls)
    assert list(r) == [2020, 2022, 2025, 2026] and r[2026].endswith("30-09-26.xlsx")


def test_leer_colocaciones_estructura_real():
    df = tesoro.leer_colocaciones(xlsx_2026(), 2026)
    assert set(df["tipo_hoja"]) == {"colocacion", "isp", "canje", "otras"}
    assert not df["instrumento"].str.startswith("(").any() and not (df["instrumento"] == "Total").any()
    canje = df[df["tipo_hoja"] == "canje"].iloc[0]                  # encabezado con doble espacio: se encontró igual
    assert canje["baja_instrumento"] == "LELINK/U$D/30-07-2026" and canje["baja_ticker"] == "D30L6"
    assert canje["baja_vn_mm"] == 600 and canje["vn_mm"] == 774
    assert df[df["ticker"] == "S29E7"]["fecha_colocacion"].min() == date(2026, 7, 10)


def test_circulacion_excel():
    col = pd.concat([tesoro.leer_colocaciones(xlsx_2026(), 2026), tesoro.leer_colocaciones(xlsx_viejo(), 2025)])
    r = tesoro.circulacion_excel(col).set_index("ticker")
    d30o6 = r.loc["D30O6"]                                         # 1000 + 774 (canje) + 26 (otras)
    assert (d30o6["emitido_mm"], d30o6["otras_mm"], d30o6["bajas_mm"]) == (1774, 26, 0)
    assert r.loc["D30L6", "circulacion_excel_mm"] == 900 - 600      # el viejo pierde lo dado de baja
    lecap = r.loc["S29E7"]
    assert lecap["emitido_mm"] == 4976 and lecap["intra_sp_mm"] == 200 and lecap["circulacion_excel_mm"] == 4976
    assert bool(r.loc["S29E7", "amortiza_al_vencimiento"]) and not bool(r.loc["AO28", "amortiza_al_vencimiento"])


@pytest.fixture
def sin_red(monkeypatch):
    """Índice con dos cortes de 2026 y uno de 2025; noticias: una licitación y una conversión posteriores al corte."""
    indice = ('<a href="/sites/default/files/colocaciones_30-09-26.xlsx">Descargar</a>'
              '<a href="/sites/default/files/colocaciones_31-08-26_preliminar.xlsx">Descargar</a>'
              '<a href="/sites/default/files/colocaciones_31-12-2025_0.xlsx">Descargar</a>'
              '<a href="/sites/default/files/otro_archivo.xlsx">Descargar</a>')
    xlsx = {"colocaciones_30-09-26.xlsx": xlsx_2026(), "colocaciones_31-12-2025_0.xlsx": xlsx_viejo()}
    paginas = {tesoro.INDICE: indice, "http://n/lic": RESULTADO, "http://n/conv": CONVERSION}
    noticias = pd.DataFrame({
        "fecha": [pd.Timestamp("2026-10-20 17:15", tz=AR), pd.Timestamp("2026-10-14 17:00", tz=AR),
                  pd.Timestamp("2026-09-28 17:00", tz=AR)],
        "titulo": ["Resultado de la licitación para la conversión de la LELINK D30O6",
                   "Resultado de la licitación por efectivo de instrumentos del Tesoro Nacional",
                   "Resultado de la licitación anterior (ya incluida en el Excel)"],
        "url": ["http://n/conv", "http://n/lic", "http://n/vieja"]})
    paginas["http://n/vieja"] = RESULTADO
    monkeypatch.setattr(tesoro, "get_html", lambda url, params=None: paginas[url])
    monkeypatch.setattr(tesoro, "get_bytes", lambda url: xlsx[url.rsplit("/", 1)[-1]])
    monkeypatch.setattr(tesoro.mecon, "noticias", lambda *a, **k: noticias)


def test_circulacion_por_ticker_suma_lo_posterior_al_corte(sin_red):
    r = tesoro.circulacion_por_ticker("d30o6").iloc[0]             # minúsculas: se normaliza
    assert r["corte_excel"] == date(2026, 9, 30)
    assert r["circulacion_calculada_mm"] == 1774 + 26 - 863                  # Excel + conversión posterior (rescate)
    s = tesoro.circulacion_por_ticker("S29E7").iloc[0]
    assert s["posterior_mm"] == 700                                # solo la licitación del 14/10, no la del 28/09
    assert s["circulacion_calculada_mm"] == 4976 + 700 and s["circulacion_informada_mm"] == 6000


def test_ticker_inexistente(sin_red):
    with pytest.raises(ValueError):
        tesoro.circulacion_por_ticker("NOEXISTE")


def test_historial_licitaciones(monkeypatch):
    import pandas as pd
    from mercado_ar import tesoro
    lista = pd.DataFrame({"fecha": [pd.Timestamp("2026-10-14")], "titulo": ["Resultado de la licitación X"],
                          "url": ["http://x/1"]})
    monkeypatch.setattr(tesoro.mecon, "noticias", lambda *a, **k: lista)
    monkeypatch.setattr(tesoro, "get_html", lambda u: RESULTADO)
    h = tesoro.historial_licitaciones()
    assert not h.empty and "S29E7" in set(h["ticker"])



def test_instrumentos_sin_ticker(sin_red, monkeypatch):
    original = tesoro.colocaciones

    def sin_ticker(anios=None):
        col = original(anios)
        col.loc[col["instrumento"].str.startswith("BONAR"), "ticker"] = None
        return col

    monkeypatch.setattr(tesoro, "colocaciones", sin_ticker)
    r = tesoro.instrumentos_sin_ticker()
    assert list(r["instrumento"]) == ["BONAR/U$S/6%/31-10-2028"] and r["emitido_mm"].iloc[0] == 500



# ---------------------------------------------------------------- fechas, claves canónicas y estado

@pytest.mark.parametrize("nombre, ticker", [
    ("LECER/$/CER/16-6-2023", "X16J3"),            # mes de 1 dígito
    ("LECER/$/CER/16-06-2023", "X16J3"),           # el mismo con 2 dígitos: tiene que dar igual
    ("LELINK/U$D/16-1-2026", "D16E6"),
    ("LETES/$/31-1-2022", "S31E2"),
    ("BONCER/$/TASA CERO/30/10/2026", "TZXO6"),    # fecha con barras
    ("BONCER/$/TASA CERO/30-10-2026", "TZXO6"),
    ("LECAP/$/31-05-27", "S31Y7"),                 # año de 2 dígitos
    ("BONCER DUAL/$/CER o TAMAR+3/29-06-2029", "TXMJ9"),   # '3/29-06' no es una fecha
])
def test_ticker_de_formatos_de_fecha(nombre, ticker):
    assert tesoro.ticker_de(nombre) == ticker


@pytest.mark.parametrize("nombre", ["LETRA/CER/23-5-2022", "LETRA/VAR 3%/29-01-2021", "BONCER/1,1%/VTO 17/04/2021"])
def test_formato_viejo_sin_moneda_queda_sin_ticker(nombre):
    assert tesoro.ticker_de(nombre) is None        # sin regla confirmada: mejor sin ticker que uno inventado


def test_clave_nombre_ignora_variantes_de_escritura():
    base = tesoro.clave_nombre("LECER/$/CER/16-06-2023")
    assert tesoro.clave_nombre("LECER/$/CER/16-6-2023") == base
    assert tesoro.clave_nombre("lecer /$/CER/16-06-2023 ( R )") == base
    assert tesoro.clave_nombre("LECER/$/CER/16-06-2023***") == base
    assert tesoro.clave_nombre("LETRA/VAR  3,2%/31-03-2021 ( R )") == tesoro.clave_nombre("LETRA/VAR 3,2%/31-03-2021")
    assert tesoro.clave_nombre(None) is None and tesoro.clave_nombre(float("nan")) is None


def _op(tipo, nombre, vn, baja=None, baja_vn=0.0, ticker=None, venc="2027-01-01"):
    return {"hoja": "x", "tipo_hoja": tipo, "instrumento": nombre, "ticker": ticker, "vencimiento": date.fromisoformat(venc),
            "fecha_colocacion": date(2026, 1, 1), "vn_mm": vn, "moneda_origen": "ARP", "amortizacion": "Íntegra",
            "baja_instrumento": baja, "baja_ticker": None, "baja_vn_mm": baja_vn}


def test_circulacion_excel_une_variantes_de_un_mismo_instrumento_sin_ticker():
    col = pd.DataFrame([
        _op("colocacion", "FOO/$/16-6-2023 ( R )", 100),
        _op("colocacion", "FOO /$/16-06-2023", 50),
        _op("canje", "BAR/$/01-01-2027", 70, baja="FOO/$/16-06-2023 ***", baja_vn=40),   # la baja escribe el nombre distinto
    ])
    r = tesoro.circulacion_excel(col).set_index("clave")
    assert len(r) == 2
    foo = r.loc["FOO/$/16-06-2023"]
    assert (foo["emitido_mm"], foo["bajas_mm"], foo["circulacion_excel_mm"]) == (150, 40, 110)


def test_bajas_sin_alta_no_son_filas_quedan_aparte():
    col = pd.DataFrame([
        _op("colocacion", "FOO/$/01-01-2027", 100),
        _op("canje", "FOO/$/01-01-2027", 5, baja="NOEXISTE/$/01-01-2020", baja_vn=9),
    ])
    r = tesoro.circulacion_excel(col)
    assert list(r["clave"]) == ["FOO/$/01-01-2027"] and (r["circulacion_excel_mm"] >= 0).all()
    h = pd.DataFrame(r.attrs["bajas_sin_alta"])
    assert list(h["baja_instrumento"]) == ["NOEXISTE/$/01-01-2020"] and list(h["bajas_mm"]) == [9]
    assert tesoro.circulacion_excel(col.iloc[:1]).attrs["bajas_sin_alta"] == []
    # Con pandas < 3, un DataFrame en attrs rompía concat/print del resultado
    pd.concat([r, r]); repr(r)


def test_ticker_que_junta_bonos_distintos_se_anula():
    col = pd.DataFrame([
        _op("colocacion", "BONCER/$/3,75%+CER/20-5-2024", 10, ticker="TX24", venc="2024-05-20"),
        _op("colocacion", "BONCER/$/4%+CER/19-8-2024", 20, ticker="TX24", venc="2024-08-19"),
        _op("colocacion", "LECAP/$/29-01-2027", 7, ticker="S29E7", venc="2027-01-29"),
        _op("otras", "LECAP/$/29-01-2027", 1, ticker="S29E7", venc="2027-01-30"),      # 1 día de diferencia: es el mismo
    ])
    with pytest.warns(UserWarning, match="TX24"):
        r = tesoro.circulacion_excel(col)
    assert sorted(r["emitido_mm"]) == [7, 10, 20] and set(r["ticker"].dropna()) == {"S29E7"}


def test_estado_vencimiento():
    hoy = date(2026, 11, 14)
    assert tesoro.estado_vencimiento(date(2026, 11, 13), hoy) == "Vencido"
    assert tesoro.estado_vencimiento(date(2026, 11, 14), hoy) == "Vigente"
    assert tesoro.estado_vencimiento(pd.Timestamp("2027-01-29"), hoy) == "Vigente"
    assert tesoro.estado_vencimiento(None, hoy) is None and tesoro.estado_vencimiento(pd.NaT, hoy) is None


def test_circulacion_por_ticker_trae_estado_y_bajas_sin_alta(sin_red):
    r = tesoro.circulacion_por_ticker()
    assert r.columns.get_loc("estado") == r.columns.get_loc("vencimiento") + 1
    assert set(r["estado"].dropna()) <= {"Vigente", "Vencido"}
    assert "bajas_sin_alta" in r.attrs


def test_fecha_en_texto_ignora_fechas_imposibles():
    assert tesoro._fecha("LECAP/$/29-01-2027") == date(2027, 1, 29)
    assert tesoro._fecha("16-6-2023") == date(2023, 6, 16) and tesoro._fecha("30/10/2026") == date(2026, 10, 30)
    assert tesoro._fecha("31-04-2026 / 30-04-2026") == date(2026, 4, 30)            # toma la última válida
    assert tesoro._fecha("30-04-2026 / 31-04-2026") == date(2026, 4, 30)            # la última es imposible: usa la anterior
    with pytest.warns(UserWarning, match="31/4/2027"):
        assert tesoro._fecha("31/4/2027") is None                                   # no rompe: devuelve None y avisa
    assert tesoro._fecha("3/31/2023") is None


def test_ticker_de_con_fecha_imposible_no_rompe():
    assert tesoro.ticker_de("LECAP/$/31-04-2026", None, 2020) is None      # fecha imposible: sin ticker, sin excepción
    assert tesoro.ticker_de("LECAP/$/15-13-2026", None, 2020) is None
    assert tesoro.ticker_de("LECAP/$/31-04-2026") is None
    assert tesoro.ticker_de("LECAP/$/15-13-2026") is None


@pytest.mark.parametrize("nombre, esperado", [
    ("BONAR DUAL/U$S/3,25%/31-01-2025", "TDE25"),
    ("BONCER/$/4,25%+CER/14-2-2025", "T2X5"),
    ("BONCER-BTS/$/4,25%+CER/23-5-2025", "T4X5"),
    ("BONCER/$/4,5%+CER/18-06-2025", "T3X5"),
    ("BONCER/$/1,80+CER/09-11-2025", "TX25"),
    ("BONCER/$/1,80+CER/9-11-2025", "TX25"),     # misma clave con otro formato de fecha
    ("boncer/$/4,25%+cer/14-02-2025", "T2X5"),   # mayúsculas/minúsculas
])
def test_ticker_de_casos_especiales_2025(nombre, esperado):
    assert tesoro.ticker_de(nombre) == esperado


@pytest.mark.parametrize("nombre, esperado", [
    ("BONTE TASA DUAL /$/16-03-2026  - Paga en pesos", "TTM26"),
    ("BONTE TASA DUAL /$/30-06-2026  - Paga en pesos", "TTJ26"),
    ("BONTE TASA DUAL /$/15-09-2026  - Paga en pesos", "TTS26"),
    ("BONTE TASA DUAL /$/15-12-2026  - Paga en pesos", "TTD26"),
    ("BONTE TASA DUAL /$/16-3-2026", "TTM26"),   # otro formato de fecha
])
def test_ticker_de_bonte_tasa_dual(nombre, esperado):
    assert tesoro.ticker_de(nombre) == esperado


@pytest.mark.parametrize("nombre, motivo", [
    ("BONTE/$/BADLAR/Decr.458-2021/05-07-2030", "Resolución 31-2021"),
    ("Bono del Tesoro Nacional  5-7-30", "Resolución 31-2021"),     # mismo bono, otra grafía
    ("Bono del Tesoro Nacional  05-07-2030", "Resolución 31-2021"),
    ("Bono del Tesoro Nacional  17-8-31", "Resolución 35-2021"),
    ("BONAR DUAL 2036/U$S/29-09-2036", "DNU 164-2023"),
])
def test_ticker_de_instrumentos_sin_ticker(nombre, motivo):
    # No tienen ticker (None); el motivo es la norma, y las grafías de un mismo bono comparten clave de suma
    assert tesoro.ticker_de(nombre) is None
    assert tickers.motivo_sin_ticker(nombre) == motivo
    assert tickers.grupo_sin_ticker(nombre) == f"SIN TICKER: {motivo}"


@pytest.mark.parametrize("nombre", [
    "BONCAP TASA DUAL /$/15-12-2026",
    "BONTE TASA DUAL /$/15-12-2026  - Paga en pesos ",
])
def test_ticker_de_ttd26(nombre):
    assert tesoro.ticker_de(nombre) == "TTD26"


def test_vencimiento_de_columna_contradice_al_nombre_manda_el_nombre():
    """Caso real: 'BONCAP TASA DUAL /$/15-12-2026' con 15-12-2025 en la columna de vencimiento del Excel.
    Ya no se anula TTD26 por 'vencimientos distintos': los dos nombres (BONCAP y BONTE) son el mismo bono."""
    wb = Workbook(); wb.active.title = "Portada"
    ws = wb.create_sheet("Bonos"); ws.append(["Bonos"]); ws.append([]); ws.append(H)
    ws.append(fila("BONCAP TASA DUAL /$/15-12-2026", "2025-12-15", "2025-06-01", 100, mon="ARP"))   # columna errónea
    ws.append(fila("BONTE TASA DUAL /$/15-12-2026  - Paga en pesos", "2026-12-15", "2025-07-01", 50, mon="ARP"))
    buf = BytesIO(); wb.save(buf)
    with pytest.warns(UserWarning, match="distinto al del nombre"):
        col = tesoro.leer_colocaciones(buf.getvalue(), 2026)
    assert set(col["ticker"]) == {"TTD26"}
    assert set(col["vencimiento"]) == {date(2026, 12, 15)}
    r = tesoro.circulacion_excel(col)
    assert list(r["ticker"]) == ["TTD26"] and r["emitido_mm"].iloc[0] == 150


# ---------------------------------------------------------------- conversiones: formatos y noticias mixtas

CONVERSION_SIN_TOTAL = """<html><body><article><table><thead><tr>
<th>Detalle del Instrumento a ser suscripto con LELINK D30N6</th><th>VNO Ofertado (*)</th><th>VNO Adjudicado (*)</th>
<th>Precio de corte por cada VNO USD 1.000</th><th>VNO a ser rescatado de la LELINK D30N6 (*)</th></tr></thead><tbody>
<tr><td>LETRA ... CON VENCIMIENTO 29 DE ENERO DE 2027 (D29E7 - nueva)</td>
<td>USD 3.328</td><td>USD 2.875</td><td>USD 992,33</td><td>USD 2.854</td></tr>
</tbody></table></article></body></html>"""

# Noticia mixta: licitación por efectivo (con circulación) + conversiones con otros encabezados ('a Rescatar del', 'A INTEGRAR')
MIXTA = """<html><body><article>
<table><thead><tr><th></th><th>Resumen</th></tr></thead><tbody><tr><td>Ofertas</td><td>10</td></tr></tbody></table>
<table><thead><tr><th>Instrumento a Tasa Fija</th><th>VNO Ofertado (*)</th><th>VNO Adjudicado (*)</th>
<th>TIREA</th><th>VNO Total en Circulación (*)</th></tr></thead><tbody>
<tr><td>LETRA ... VENCIMIENTO 12 DE JUNIO DE 2026 (S12J6 - nueva)</td><td>$ 5.422</td><td>$ 4.937</td><td>28,32%</td><td>$ 4.937</td></tr>
</tbody></table>
<table><thead><tr><th>Detalle Nuevos Instrumentos</th><th>VNO Ofertado (*)</th><th>VNO Adjudicado (*)</th>
<th>TIREA</th><th>VNO a Rescatar del TZV26</th></tr></thead><tbody>
<tr><td>BONO ... VENCIMIENTO 30 DE JUNIO DE 2028 (OPCION 1 - TZV28 – reapertura)</td><td>USD 448</td><td>USD 336</td><td>7,83%</td><td>USD 289</td></tr>
</tbody></table>
<table><thead><tr><th>CONVERSIÓN TZX26 - Detalle Nuevos Instrumentos</th><th>VNO Ofertado (*)</th><th>VNO Adjudicado (*)</th>
<th>VNO DEL TZX26 A INTEGRAR POR LOS OFERENTES</th></tr></thead><tbody>
<tr><td></td><td></td><td></td><td></td></tr>
<tr><td>BONO DUAL ... 15 DE DICIEMBRE DE 2028 - OPCIÓN 1 - (TTD28 - nuevo)</td><td>$ 441</td><td>$ 324</td><td>$ 74</td></tr>
<tr><td>BONO DUAL ... 14 DE DICIEMBRE DE 2029 - OPCIÓN 2 - (nuevo)</td><td>$ 823</td><td>$ 734</td><td>$ 155</td></tr>
</tbody></table>
</article></body></html>"""


def test_parsear_conversion_sin_fila_total_suma_las_filas():
    df = tesoro.parsear_conversion(CONVERSION_SIN_TOTAL, pd.Timestamp("2026-11-17", tz=AR), "http://x").set_index("ticker")
    assert df.loc["D29E7", "delta_mm"] == 2875 and df.loc["D30N6", "delta_mm"] == -2854


def test_noticia_mixta_aporta_a_licitaciones_y_a_conversiones():
    f = pd.Timestamp("2026-06-10", tz=AR)
    lic = tesoro.parsear_resultado(MIXTA, f, "http://x")
    assert list(lic["ticker"]) == ["S12J6"] and lic["vn_circulacion"].iloc[0] == 4937
    with pytest.warns(UserWarning, match="sin ticker"):          # la opción 2 no trae ticker: se avisa
        conv = tesoro.parsear_conversion(MIXTA, f, "http://x")
    d = conv.set_index("ticker")["delta_mm"]
    assert d["TZV28"] == 336 and d["TZV26"] == -289               # ticker detrás de 'OPCION 1 -'
    assert d["TTD28"] == 324 and d["TZX26"] == -(74 + 155)        # lo rescatado cuenta aunque el nuevo no tenga ticker
    assert "S12J6" not in d.index


def test_movimientos_y_circulacion_a_una_fecha(sin_red):
    mov = tesoro.movimientos()
    assert set(mov.columns) == set(tesoro.COLS_MOV) and mov.attrs["corte"] == date(2026, 9, 30)
    d30o6 = mov[mov["clave"] == "D30O6"]
    assert d30o6["delta_mm"].sum() == 1774 + 26 - 863
    assert set(d30o6["concepto"]) == {"colocacion", "otras", "conversion"}
    # A una fecha anterior: solo lo liquidado hasta ese día (colocación del 05-05 y otras del 01-06)
    r = tesoro.circulacion_por_ticker("D30O6", fecha="2026-06-15").iloc[0]
    assert r["circulacion_calculada_mm"] == 1000 + 26 and r["posterior_mm"] == 0
    # Entre la licitación del 14/10 (liquida 16/10) y la conversión del 20/10 (liquida 22/10)
    s = tesoro.circulacion_por_ticker("S29E7", fecha="2026-10-19").iloc[0]
    assert s["posterior_mm"] == 700
    assert tesoro.circulacion_por_ticker("D30O6", fecha="2026-10-19").iloc[0]["posterior_mm"] == 0


def test_circulacion_por_ticker_saca_los_vencidos_antes_de_2025(sin_red, monkeypatch):
    original = tesoro.colocaciones

    def con_viejo(anios=None):                     # agregamos una LECAP que venció en 2024
        col = original(anios)
        viejo = col.iloc[[0]].assign(instrumento="LECAP/$/31-01-2024", ticker="S31E4", vencimiento=date(2024, 1, 31))
        out = pd.concat([col, viejo], ignore_index=True)
        out.attrs = col.attrs
        return out

    monkeypatch.setattr(tesoro, "colocaciones", con_viejo)
    assert "S31E4" not in set(tesoro.circulacion_por_ticker()["ticker"])
    assert "S31E4" in set(tesoro.circulacion_por_ticker(vencimiento_desde=None)["ticker"])
    with pytest.raises(ValueError, match="vencimiento_desde"):
        tesoro.circulacion_por_ticker("S31E4")


# Instrumento nuevo sin ticker en la noticia (como M30A7 el 11-11-2026) y tabla con el encabezado partido:
# 'VNO Total en Circulación' cae en una fila de datos y la TIREA viene pegada a la circulación ('4,00% | $ 2.434.341')
NUEVA = """<html><body><article>
<table><thead><tr><th>INSTRUMENTO A TASA VARIABLE</th><th>VNO Ofertado (*)</th><th>VNO Adjudicado (*)</th>
<th>Valor Efectivo Adjudicado (*)</th><th>Margen Sobre TAMAR de Corte</th><th>TIREA</th>
<th>VNO Total en Circulación (*)</th></tr></thead><tbody>
<tr><td>LETRA DEL TESORO NACIONAL EN PESOS A TASA TAMAR CON VENCIMIENTO 30 DE ABRIL DE 2027 (nueva)</td>
<td>$ 4.163.840</td><td>$ 3.513.769</td><td>$ 3.513.769</td><td>2,50%</td><td>29,87%</td><td>$ 3.513.769</td></tr>
</tbody></table>
<table><thead><tr><th>Instrumento a tasa variable</th><th>VNO Ofertado (*)</th><th>VNO Adjudicado (*)</th>
<th>Valor Efectivo Adjudicado (*)</th><th>Precio de corte por cada VNO $ 1.000</th><th>TIREA sobre CER</th></tr></thead><tbody>
<tr><td></td><td>VNO Total en Circulación (*)</td><td></td><td></td><td></td><td></td></tr>
<tr><td>BONO DEL TESORO NACIONAL EN PESOS DUAL CER / TAMAR CON VENCIMIENTO 29 DE JUNIO DE 2029 (TXMJ9 - reapertura)</td>
<td>$ 3.521.021</td><td>$ 2.909.319</td><td>$ 2.449.647</td><td>$ 842,00</td><td>6,19% | $ 4.095.802</td></tr>
</tbody></table>
</article></body></html>"""


def test_parsear_resultado_no_descarta_instrumentos_nuevos_ni_tablas_mal_armadas():
    df = tesoro.parsear_resultado(NUEVA, pd.Timestamp("2026-11-11", tz=AR), "http://x").set_index("ticker")
    m = df.loc["M30A7"]                                             # sin ticker en la noticia: se deriva con tickers.py
    assert m["ticker_origen"] == "derivado" and m["vno_adjudicado"] == 3513769 and m["vencimiento"] == date(2027, 4, 30)
    t = df.loc["TXMJ9"]                                             # encabezado partido y celda con dos valores
    assert t["ticker_origen"] == "noticia" and t["vno_adjudicado"] == 2909319
    assert t["tirea"] == pytest.approx(0.0619) and t["vn_circulacion"] == 4095802


@pytest.mark.parametrize("descripcion, esperado", [
    ("LETRA DEL TESORO NACIONAL EN PESOS A TASA TAMAR CON VENCIMIENTO 30 DE ABRIL DE 2027 (nueva)", "M30A7"),
    ("LETRA DEL TESORO NACIONAL CAPITALIZABLE EN PESOS CON VENCIMIENTO 17 DE JULIO DE 2026 (nuevo - S17L6)", "S17L6"),
    ("BONO DEL TESORO NACIONAL EN PESOS CERO CUPÓN CON AJUSTE POR CER VENCIMIENTO 31 DE MARZO 2028 (nuevo)", "TZXM8"),
    ("BONO DEL TESORO NACIONAL EN DOLARES ESTADOUNIDENSES CERO CUPON CON VENCIMIENTO 30 DE JUNIO DE 2027 (nuevo)", "TZV27"),
    ("BONO DEL TESORO NACIONAL EN DOLARES ESTADOUNIDENSES 6% CON VENCIMIENTO 29 DE OCTUBRE DE 2027 (BONAR 2027 - reapertura)", "AO27"),
    ("BONO DEL TESORO NACIONAL EN PESOS DUAL CER / TAMAR CON VENCIMIENTO 15 DE DICIEMBRE DE 2028 (nuevo)", "TXMD8"),
])
def test_ticker_en_descripcion(descripcion, esperado):
    assert tesoro.ticker_en_descripcion(descripcion)[0] == esperado


def test_circulacion_por_ticker_instrumento_emitido_despues_del_corte(sin_red, monkeypatch):
    get_html, noticias = tesoro.get_html, tesoro.mecon.noticias()
    monkeypatch.setattr(tesoro, "get_html", lambda url, params=None: NUEVA if url == "http://n/nueva" else get_html(url))
    nueva = pd.DataFrame({"fecha": [pd.Timestamp("2026-10-21 17:00", tz=AR)], "titulo": ["Resultado de la licitación"],
                          "url": ["http://n/nueva"]})
    monkeypatch.setattr(tesoro.mecon, "noticias", lambda *a, **k: pd.concat([nueva, noticias], ignore_index=True))

    r = tesoro.circulacion_por_ticker("M30A7").iloc[0]              # no está en el Excel (corte 30-09)
    assert r["fuente"] == "noticias" and r["emitido_mm"] == 0
    assert r["circulacion_calculada_mm"] == 3513769 and r["circulacion_informada_mm"] == 3513769
    assert r["vencimiento"] == date(2027, 4, 30) and r["moneda_origen"] == "ARP" and r["estado"] == "Vigente"
    assert tesoro.circulacion_por_ticker("S29E7").iloc[0]["fuente"] == "excel"
    with pytest.raises(ValueError):                                 # antes de liquidarse no existía
        tesoro.circulacion_por_ticker("M30A7", fecha="2026-10-22")
    with pytest.raises(ValueError):                                 # con `anios` no se agregan instrumentos de noticias
        tesoro.circulacion_por_ticker("M30A7", anios=[2026])
