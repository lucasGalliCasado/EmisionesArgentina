import json
from pathlib import Path
from mercado_ar import rava

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "rava_mep.json").read_text(encoding="utf-8"))


def _fake(data):
    return lambda url, params=None: data


def test_fecha_no_se_corre(monkeypatch):
    monkeypatch.setattr(rava, "get_json", _fake(FIXTURE))
    df = rava.serie("dolar_mep", desde="2026-10-01", hasta="2026-10-31")
    assert df["fecha"].iloc[0].strftime("%Y-%m-%d") == "2026-10-01"     # '2026-10-01T00:00:00.000Z' no pasa al 30/09


def test_recorta_rango_y_usa_precio_como_valor(monkeypatch):
    monkeypatch.setattr(rava, "get_json", _fake(FIXTURE))
    df = rava.serie("dolar_mep", desde="2026-10-01", hasta="2026-10-31")
    assert len(df) == 22                                    # el fixture trae de sep a nov: queda solo octubre
    assert list(df.columns) == ["fecha", "valor", "apertura", "maximo", "minimo"]
    assert df["valor"].iloc[0] == 1552.44 and df["valor"].iloc[-1] == 1573.62


def test_simbolo_con_espacio_codificado(monkeypatch):
    pedidos = []
    monkeypatch.setattr(rava, "get_json", lambda url, params=None: pedidos.append(url) or FIXTURE)
    rava.serie("riesgo_pais", desde="2026-10-01")
    assert pedidos[0].endswith("RIESGO%20PAIS")


def test_sin_datos(monkeypatch):
    monkeypatch.setattr(rava, "get_json", _fake({"simbolo": "X", "datos": []}))
    assert rava.serie("dolar_mep").empty


def test_fechas_repetidas_deja_la_ultima(monkeypatch):
    datos = {"datos": [
        {"precio": 1.0, "maximo": 1, "minimo": 1, "apertura": 1, "fecha": "2026-10-05T00:00:00.000Z"},
        {"precio": 2.0, "maximo": 1, "minimo": 1, "apertura": 1, "fecha": "2026-10-05T00:00:00.000Z"}]}
    monkeypatch.setattr(rava, "get_json", _fake(datos))
    df = rava.serie("dolar_mep", desde="2026-10-01", hasta="2026-10-31")
    assert list(df["valor"]) == [2.0]
