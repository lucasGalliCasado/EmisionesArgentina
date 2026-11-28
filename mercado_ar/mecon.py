"""Noticias del Ministerio de Economía (argentina.gob.ar). Fuente NO oficial: scraping de HTML,
puede cambiar sin aviso. Devuelve fecha, título y URL de cada noticia, de la más nueva a la más vieja."""
import time
import unicodedata
import warnings
from urllib.parse import urljoin, urlparse
import pandas as pd
from bs4 import BeautifulSoup
from ._util import get_html

SITIO = "https://www.argentina.gob.ar"
FUENTES = {"finanzas": "/node/77983/noticias", "economia": "/node/50691/noticias"}
CLAVES_LICITACION = ["llamado a licitacion", "resultado de la licitacion", "conversion",
                     "canje", "segunda vuelta"]


def _parsear(html) -> list[dict]:
    filas = []
    for a in BeautifulSoup(html, "html.parser").select("a.panel"):
        url = urljoin(SITIO, a["href"])
        if not urlparse(url).path.startswith("/noticias/"):
            continue
        filas.append({"fecha": a.find("time")["datetime"],
                      "titulo": a.find("h3").get_text(" ", strip=True),
                      "url": url})
    return filas


def noticias(fuente="finanzas", paginas=1, desde=None) -> pd.DataFrame:
    """Noticias del Ministerio, de la más nueva a la más vieja (16 por página).
    fuente: 'finanzas' (Secretaría de Finanzas) o 'economia' (todo el Ministerio).
    desde: fecha mínima ('YYYY-MM-DD'); corta la descarga al llegar a noticias más viejas."""
    filas = []
    for n in range(paginas):
        pagina = _parsear(get_html(SITIO + FUENTES[fuente], {"page": n}))
        if not pagina:
            warnings.warn("Página sin noticias: fin del listado o cambió la estructura del sitio.")
            break
        filas += pagina
        if desde and all(f["fecha"][:10] < str(desde) for f in pagina):
            break
        time.sleep(1)                                     # no golpear el sitio
    df = pd.DataFrame(filas, columns=["fecha", "titulo", "url"]).drop_duplicates("url")
    df["fecha"] = pd.to_datetime(df["fecha"]).dt.tz_localize("America/Argentina/Buenos_Aires")
    if desde:
        df = df[df["fecha"].dt.date >= pd.Timestamp(desde).date()]
    return df.reset_index(drop=True)


def es_licitacion(titulo) -> bool:
    """True si el título habla de un llamado, resultado, conversión o canje."""
    t = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode().lower()
    return any(c in t for c in CLAVES_LICITACION)
