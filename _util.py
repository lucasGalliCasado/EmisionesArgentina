"""Lo único compartido entre fuentes: pedidos HTTP y fechas. Todo se lee en memoria, nada se guarda en disco."""
import re
from datetime import date, datetime
from typing import Any
import pandas as pd
import requests


def get_json(url, params=None) -> Any:
    r = requests.get(url, params=params, timeout=30, headers={"User-Agent": "mercado-ar"})
    r.raise_for_status()          # si la fuente falla, el error sube tal cual
    return r.json()


def get_html(url, params=None) -> str:
    r = requests.get(url, params=params, timeout=20,
                     headers={"User-Agent": "Mozilla/5.0 (compatible; mercado-ar/0.1)"})
    r.raise_for_status()
    #devolvemos el texto del objeto tipo response
    return r.text


def get_bytes(url:str) -> bytes:
    """Descarga un archivo (ej. un Excel) y lo devuelve como bytes, sin guardarlo en disco."""
    r = requests.get(url, timeout=60, headers={"User-Agent": "mercado-ar"})
    r.raise_for_status()
    return r.content


def a_fecha(x) -> date | None:
    """Acepta None, 'YYYY-MM-DD', date o datetime y devuelve date (o None)."""
    if x is None or isinstance(x, date) and not isinstance(x, datetime):
        return x
    return x.date() if isinstance(x, datetime) else date.fromisoformat(x)


def a_serie(df, desde, hasta) -> pd.DataFrame:
    """Deja el DataFrame listo: fechas reales, orden ascendente, sin duplicados, en rango."""
    if df.empty:
        return pd.DataFrame({"fecha": pd.to_datetime([]), "valor": []})
    df = df.assign(fecha=pd.to_datetime(df["fecha"].str[:10]), valor=df["valor"].astype(float))
    df = df.drop_duplicates("fecha", keep="last").sort_values("fecha")
    return df[(df["fecha"].dt.date >= desde) & (df["fecha"].dt.date <= hasta)].reset_index(drop=True)


# Fecha dentro de un nombre de instrumento. Los Excel la escriben de varias formas: '29-01-2027', '16-6-2023' (mes de 1 dígito),
# '30/10/2026' (barras) o '31-05-27' (año de 2 dígitos). El separador tiene que ser el mismo en las dos posiciones:
# si no, 'TAMAR+3/29-06-2029' se leería como la fecha '3/29-06'.
_FECHA_TEXTO = re.compile(r"(?<!\d)(?:(\d{1,2})-(\d{1,2})-(\d{4}|\d{2})|(\d{1,2})/(\d{1,2})/(\d{4}|\d{2}))(?!\d)")


def fechas_en(texto) -> list[tuple[str, str, str]]:
    """Todas las fechas de un texto, en orden, como tuplas de strings (dia, mes, año): '16-6-2023' -> ('16', '6', '2023')."""
    return [(m[0] or m[3], m[1] or m[4], m[2] or m[5]) for m in _FECHA_TEXTO.findall(texto)]


def fechas_a_guiones(texto) -> str:
    """Escribe todas las fechas del texto como dd-mm-aaaa: '16-6-2023' -> '16-06-2023', '30/10/2026' -> '30-10-2026',
    '31-05-27' -> '31-05-2027'. tickers.py y aux_tesoro.py parten el nombre por '/', así que una fecha con barras les rompe el parseo."""
    def reemplazo(m) -> str:
        dia, mes, anio = (m[1] or m[4]), (m[2] or m[5]), (m[3] or m[6])
        anio = int(anio)
        if anio < 100:
            anio += 2000
        return f"{int(dia):02d}-{int(mes):02d}-{anio}"
    return _FECHA_TEXTO.sub(reemplazo, texto)
