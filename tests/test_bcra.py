import json
from pathlib import Path
import pandas as pd
import pytest
from mercado_ar import bcra

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "bcra_a3500.json").read_text(encoding="utf-8"))


def _fake(data):
    return lambda url, params=None: data


def test_serie_ascendente_y_float(monkeypatch):
    monkeypatch.setattr(bcra, "get_json", _fake(FIXTURE))          # respuesta real: viene de la más nueva a la más vieja
    df = bcra.serie("a3500", desde="2026-10-01", hasta="2026-10-31")
    assert list(df.columns) == ["fecha", "valor"]
    assert df["fecha"].is_monotonic_increasing
    assert df["valor"].dtype == float
    assert len(df) == 21
    assert df.iloc[0]["valor"] == 1523.2254 and str(df.iloc[0]["fecha"].date()) == "2026-10-01"
    assert df.iloc[-1]["valor"] == 1537.3487 and str(df.iloc[-1]["fecha"].date()) == "2026-10-30"


def test_recorta_rango(monkeypatch):
    monkeypatch.setattr(bcra, "get_json", _fake(FIXTURE))
    df = bcra.serie("a3500", desde="2026-10-15", hasta="2026-10-31")
    assert len(df) == 12 and df["fecha"].min() >= pd.Timestamp("2026-10-15")


def test_duplicados_deja_el_ultimo(monkeypatch):
    datos = {"results": [{"detalle": [{"fecha": "2026-10-21", "valor": 1521.0},
                                      {"fecha": "2026-10-20", "valor": 1519.5},
                                      {"fecha": "2026-10-20", "valor": 1520.0}]}]}
    monkeypatch.setattr(bcra, "get_json", _fake(datos))
    df = bcra.serie("a3500", desde="2026-10-01", hasta="2026-10-31")
    assert df["fecha"].is_unique
    assert df.loc[df["fecha"] == "2026-10-20", "valor"].iloc[0] == 1520.0


def test_pide_el_id_correcto(monkeypatch):
    pedidos = []
    monkeypatch.setattr(bcra, "get_json", lambda url, params=None: pedidos.append((url, params)) or FIXTURE)
    bcra.serie("tamar_tna", desde="2026-10-01", hasta="2026-10-31")
    assert pedidos[0][0].endswith("/44")
    assert pedidos[0][1]["limit"] == 3000


def test_sin_datos(monkeypatch):
    monkeypatch.setattr(bcra, "get_json", _fake({"results": [{"detalle": []}]}))
    assert bcra.serie("a3500").empty


def test_mas_de_3000_filas_falla(monkeypatch):
    filas = [{"fecha": "2026-10-01", "valor": 1.0}] * 3000
    monkeypatch.setattr(bcra, "get_json", _fake({"results": [{"detalle": filas}]}))
    with pytest.raises(ValueError):
        bcra.serie("a3500")


def test_nombre_desconocido():
    with pytest.raises(KeyError):
        bcra.serie("no_existe")
