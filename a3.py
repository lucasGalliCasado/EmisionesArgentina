"""A3 Mercados (marketdata) y CEM de Matbarofex.

Los tres endpoints son NO oficiales (sin contrato): pueden cambiar sin aviso. No requieren clave.
Pendientes por confirmar: unidad de `volumen` en Forex y qué cotización del BNA es el spot del CEM
(comprador, vendedor o promedio)."""
import json
from datetime import date, timedelta
import pandas as pd
from ._util import get_json, a_fecha, a_serie

URL_FOREX = "https://api.marketdata.mae.com.ar/api/mercado/titulo/historicoforex/volumenoperado"
CEM = "https://apicem.matbarofex.com.ar/api/v2/spot-prices"
LICITACIONES = "https://api.marketdata.mae.com.ar/api/mercado/licitaciones"
ZONA = "America/Argentina/Buenos_Aires"


def volumen_forex(desde=None, hasta=None, segmento="NoValue") -> pd.DataFrame:
    """Volumen operado en Forex por día (A3, no oficial). segmento='M' para el MULC.

    Las variables desde y hasta son variables string de la forma 'YYYY-MM-DD'.s

    Columnas: fecha, valor (volumen; unidad a confirmar), cant_millones. Sin 'desde', trae 30 días.
    El endpoint admite 180 días por pedido: los rangos largos se parten en tramos."""
    hasta = a_fecha(hasta) or date.today()
    desde = a_fecha(desde) or hasta - timedelta(days=30)
    filas, ini = [], desde
    while ini <= hasta:
        fin = min(ini + timedelta(days=179), hasta)
        o_titulo = json.dumps({"fechaDesde": ini.isoformat(), "fechaHasta": fin.isoformat(),
                               "codigoSegmento": segmento})
        filas += get_json(URL_FOREX, {"oTitulo": o_titulo})
        ini = fin + timedelta(days=1)
    df = pd.DataFrame(filas, columns=["fecha", "volumen", "cant_Millones"])
    df = df.rename(columns={"volumen": "valor", "cant_Millones": "cant_millones"})
    return a_serie(df, desde, hasta)


def bna_spot() -> dict:
    """Último spot del BNA según el CEM de Matbarofex (no oficial). Devuelve {'fecha', 'valor'}."""
    d = get_json(CEM, {"spot": "BNA", "pageSize": 1, "sort": "dateTime", "sortDir": "DESC",
                       "market": "ROFX"})["data"][0]
    return {"fecha": d["dateTime"][:10], "valor": d["price"]}


def bna_historico(desde=None, hasta=None) -> pd.DataFrame:
    """Serie diaria del spot del BNA (CEM, no oficial), en ARS por USD. Sin 'desde', trae el último año."""
    hasta = a_fecha(hasta) or date.today()
    desde = a_fecha(desde) or hasta - timedelta(days=365)
    data = get_json(CEM, {"spot": "BNA", "from": desde.isoformat(), "to": hasta.isoformat(),
                          "pageSize": 5000, "market": "ROFX"})
    if data["totalEntries"] > 5000:
        raise ValueError("Más de 5000 datos: acortá el rango.")
    df = pd.DataFrame(data["data"], columns=["dateTime", "price"])
    return a_serie(df.rename(columns={"dateTime": "fecha", "price": "valor"}), desde, hasta)


def licitaciones() -> pd.DataFrame:
    """Calendario de próximas licitaciones y colocaciones (A3, no oficial).

    Es un calendario de eventos futuros: no trae montos, precios ni resultados.
    Columnas: id, titulo, inicio, fin (con hora de Buenos Aires)."""
    eventos = get_json(LICITACIONES)["events"]
    df = pd.DataFrame(eventos, columns=["id", "title", "start", "end"])
    for c in ("start", "end"):
        df[c] = pd.to_datetime(df[c], utc=True).dt.tz_convert(ZONA)
    df = df.rename(columns={"title": "titulo", "start": "inicio", "end": "fin"})
    return df.sort_values("inicio").reset_index(drop=True)
