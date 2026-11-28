import pandas as pd
from mercado_ar import derivadas


def _s(fechas, valores):
    return pd.DataFrame({"fecha": pd.to_datetime(fechas), "valor": valores})


def test_brecha():
    mep, a3500 = _s(["2026-10-01"], [1500.0]), _s(["2026-10-01"], [1000.0])
    assert derivadas.brecha(mep, a3500)["valor"].iloc[0] == 50.0


def test_solo_fechas_en_comun():
    mep = _s(["2026-10-01", "2026-10-02"], [1500.0, 1600.0])
    a3500 = _s(["2026-10-02", "2026-10-03"], [1000.0, 1000.0])
    df = derivadas.brecha(mep, a3500)
    assert list(df["fecha"].dt.strftime("%Y-%m-%d")) == ["2026-10-02"]


def test_denominador_cero_no_rompe():
    df = derivadas.brecha(_s(["2026-10-01"], [1500.0]), _s(["2026-10-01"], [0.0]))
    assert df.empty
