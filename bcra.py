"""BCRA: Estadísticas Monetarias v4.0 (API oficial, pública, sin clave).

Notas:
  - `compras_divisas` es una proxy del MULC (variación de reservas por compra de divisas).
  - `repos_1d_monto` son pases entre terceros, no el stock del BCRA.
  - El último dato suele tener 1-2 días de rezago."""
from datetime import date, timedelta
import pandas as pd
from ._util import get_json, a_fecha, a_serie

BASE = "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias"

SERIES = {
    "a3500": 5,              # tipo de cambio mayorista de referencia (ARS por USD)
    "tamar_tna": 44,         # TAMAR bancos privados, nominal anual (% TNA)
    "tamar_tea": 45,         # TAMAR bancos privados, efectivo anual (% TEA)
    "repos_1d_monto": 151,   # pases entre terceros a 1 día, monto (millones ARS)
    "repos_1d_tasa": 150,    # pases entre terceros a 1 día, tasa (% TNA)
    "reservas": 1,           # reservas internacionales (millones USD)
    "compras_divisas": 78,   # variación de reservas por compra de divisas (millones USD)
}


def serie(nombre, desde=None, hasta=None) -> pd.DataFrame:
    """Serie diaria del BCRA. Sin 'desde', trae el último año."""
    hasta = a_fecha(hasta) or date.today()
    desde = a_fecha(desde) or hasta - timedelta(days=365)
    data = get_json(f"{BASE}/{SERIES[nombre]}",
                    {"desde": desde.isoformat(), "hasta": hasta.isoformat(), "limit": 3000})
    filas = data["results"][0]["detalle"]
    if len(filas) >= 3000:
        raise ValueError("El BCRA devuelve hasta 3000 datos por pedido: acortá el rango.")
    return a_serie(pd.DataFrame(filas, columns=["fecha", "valor"]), desde, hasta)
