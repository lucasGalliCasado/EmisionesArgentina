import json
from pathlib import Path
import pytest
from mercado_ar import a3

FX = Path(__file__).parent / "fixtures"
CEM = json.loads((FX / "cem_bna.json").read_text(encoding="utf-8"))
CEM_SPOT = json.loads((FX / "cem_bna_spot.json").read_text(encoding="utf-8"))
LIC = json.loads((FX / "a3_licitaciones.json").read_text(encoding="utf-8"))
FOREX = json.loads((FX / "a3_forex.json").read_text(encoding="utf-8"))


def _fake(data):
    return lambda url, params=None: data


def test_forex_parseo(monkeypatch):
    monkeypatch.setattr(a3, "get_json", _fake(FOREX))
    df = a3.volumen_forex("2026-10-01", "2026-10-31")
    assert list(df.columns) == ["fecha", "valor", "cant_millones"]
    assert len(df) == 21
    assert df["valor"].iloc[0] == 7252.519 and df["cant_millones"].iloc[0] == 4.772
    assert df["valor"].iloc[-1] == 6329.51005


def test_forex_parte_rangos_largos(monkeypatch):
    pedidos = []
    monkeypatch.setattr(a3, "get_json", lambda url, params=None: pedidos.append(params) or [])
    a3.volumen_forex(desde="2026-01-01", hasta="2027-02-05")
    assert len(pedidos) == 3                         # 400 días -> 3 tramos de <= 180 días
    assert json.loads(pedidos[0]["oTitulo"])["codigoSegmento"] == "NoValue"


def test_forex_segmento_mulc(monkeypatch):
    pedidos = []
    monkeypatch.setattr(a3, "get_json", lambda url, params=None: pedidos.append(params) or [])
    a3.volumen_forex("2026-10-01", "2026-10-10", segmento="M")
    assert json.loads(pedidos[0]["oTitulo"])["codigoSegmento"] == "M"


def test_forex_vacio(monkeypatch):
    monkeypatch.setattr(a3, "get_json", _fake([]))
    assert a3.volumen_forex().empty


def test_bna_historico(monkeypatch):
    monkeypatch.setattr(a3, "get_json", _fake(CEM))
    df = a3.bna_historico("2026-10-01", "2026-10-31")
    assert len(df) == 21
    assert df["valor"].iloc[0] == 1520.0 and df["valor"].iloc[-1] == 1529.5
    assert df["fecha"].is_monotonic_increasing


def test_bna_historico_demasiados_datos(monkeypatch):
    monkeypatch.setattr(a3, "get_json", _fake({**CEM, "totalEntries": 5001}))
    with pytest.raises(ValueError):
        a3.bna_historico("2000-01-01", "2026-10-21")


def test_bna_spot(monkeypatch):
    monkeypatch.setattr(a3, "get_json", _fake(CEM_SPOT))
    assert a3.bna_spot() == {"fecha": "2026-11-27", "valor": 1600.5}


def test_licitaciones_hora_argentina_y_orden(monkeypatch):
    monkeypatch.setattr(a3, "get_json", _fake(LIC))
    df = a3.licitaciones()
    assert list(df.columns) == ["id", "titulo", "inicio", "fin"]
    assert df["inicio"].is_monotonic_increasing
    assert len(df) == 56
    primero = df.iloc[0]
    assert primero["titulo"] == "ON ARCOR CLASE 7"
    assert primero["inicio"].strftime("%Y-%m-%d %H:%M") == "2026-10-01 10:00"          # 13:00Z = 10:00 BA
    assert str(primero["inicio"].tz) == "America/Argentina/Buenos_Aires"


def test_licitaciones_vacio(monkeypatch):
    monkeypatch.setattr(a3, "get_json", _fake({"events": []}))
    assert a3.licitaciones().empty
