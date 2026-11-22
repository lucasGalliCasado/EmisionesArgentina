"""Series calculadas a partir de otras."""
import pandas as pd


def brecha(num, den) -> pd.DataFrame:
    """(num / den - 1) * 100, alineando por fecha. Ej.: brecha(mep, a3500).

    Solo quedan las fechas que están en ambas series (no se rellena nada)."""
    m = num[["fecha", "valor"]].merge(den[["fecha", "valor"]], on="fecha", suffixes=("_n", "_d"))
    m = m[m["valor_d"] != 0]                    # evita dividir por cero
    return pd.DataFrame({"fecha": m["fecha"],
                         "valor": (m["valor_n"] / m["valor_d"] - 1) * 100}).reset_index(drop=True)
