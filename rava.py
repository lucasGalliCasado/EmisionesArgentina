"""Rava: dólar MEP, dólar CCL y riesgo país.

Endpoint NO oficial de rava.com: puede cambiar o cortarse sin aviso.
Un valor por fecha (el cierre, campo `precio`); `apertura`, `maximo` y `minimo` vienen como columnas extra."""
from datetime import date, timedelta
from urllib.parse import quote
import pandas as pd
from ._util import get_json, a_fecha, a_serie

BASE = "https://mercado.rava.com/api/prices/historico/ind"

SIMBOLOS = {"dolar_mep": "DOLAR MEP", "dolar_ccl": "DOLAR CCL", "riesgo_pais": "RIESGO PAIS"}


def serie(nombre, desde=None, hasta=None) -> pd.DataFrame:
    """Serie diaria de Rava (no oficial). Sin 'desde', trae el último año."""
    hasta = a_fecha(hasta) or date.today()
    desde = a_fecha(desde) or hasta - timedelta(days=365)
    dias = (date.today() - desde).days + 5     # Rava cuenta ruedas: pedimos de más y recortamos
    datos = get_json(f"{BASE}/{quote(SIMBOLOS[nombre])}", {"dias": dias})["datos"]
    df = pd.DataFrame(datos, columns=["fecha", "precio", "apertura", "maximo", "minimo"])
    return a_serie(df.rename(columns={"precio": "valor"}), desde, hasta)
