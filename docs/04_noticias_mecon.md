# 04 · Noticias del Ministerio de Economía

**Módulo:** `mercado_ar/mecon.py` · Basada en tu `instructivo_scraper_noticias_mecon.md`,
adaptada al criterio de librería liviana. Lee el HTML de los listados de argentina.gob.ar: no hay
API JSON ni RSS útil. Es la única fuente que necesita `beautifulsoup4`.

## 1. Qué trae

Por cada noticia: **título, fecha y URL**. No entra a cada noticia ni lee tablas, PDFs o Excel
(eso queda para un módulo posterior; la URL ya queda lista para una futura `leer_noticia(url)`).

| Clave       | Listado                                                         | URL (relativa a `https://www.argentina.gob.ar`) |
|-------------|-----------------------------------------------------------------|--------------------------------------------------|
| `finanzas`  | Secretaría de Finanzas (llamados/resultados de licitaciones, conversiones) | `/node/77983/noticias`            |
| `economia`  | Ministerio de Economía (todas las noticias, incluye las de Finanzas)        | `/node/50691/noticias`            |

- Paginación: `?page=N`, desde `page=0` (la más reciente). **16 noticias por página.**
- Usar las URLs con `node`: las de `/economia/noticias` muestran lo mismo pero sus links de
  paginación apuntan a `/node/<id>/noticias`.
- Una página más allá del final devuelve HTTP 200 **sin ninguna noticia** (verificado el 2026-10-21).

## 2. Estructura del HTML (verificada el 2026-10-21)

```html
<a class="panel panel-default" href="/noticias/<slug>">
  <div class="panel-body">
    <time datetime="2026-10-20 17:15:44">20 de octubre de 2026</time>
    <h3>Resultado de la licitación para la conversión de la LELINK D30O6 …</h3>
    <p class="text-muted">…bajada (puede venir vacía)…</p>
  </div>
</a>
```
- **Items:** `a.panel` cuyo path empiece con `/noticias/`. Normalizar con `urljoin` y comparar
  `urlparse(...).path`, porque en otras partes del sitio hay links absolutos.
- **Título:** texto del `h3` con `get_text(" ", strip=True)`.
- **Fecha:** atributo `datetime` de `<time>` (`"%Y-%m-%d %H:%M:%S"`, hora argentina). Usar el
  atributo, no el texto en castellano.
- Comprobado en vivo: la página 0 de `finanzas` trae 16 items y el primero es
  "Resultado de la licitación para la conversión de la LELINK D30O6…" del 2026-10-20 17:15:44.

## 3. Código completo

Primero, en `_util.py` (junto a `get_json`), un pedido que devuelve texto en vez de JSON:

```python
def get_html(url, params=None):
    r = requests.get(url, params=params, timeout=20,
                     headers={"User-Agent": "Mozilla/5.0 (compatible; mercado-ar/0.1)"})
    r.raise_for_status()
    return r.text
```

Y `mecon.py`:

```python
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


def _parsear(html):
    filas = []
    for a in BeautifulSoup(html, "html.parser").select("a.panel"):
        url = urljoin(SITIO, a["href"])
        if not urlparse(url).path.startswith("/noticias/"):
            continue
        filas.append({"fecha": a.find("time")["datetime"],
                      "titulo": a.find("h3").get_text(" ", strip=True),
                      "url": url})
    return filas


def noticias(fuente="finanzas", paginas=1, desde=None):
    """Noticias del Ministerio, de la más nueva a la más vieja.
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


def es_licitacion(titulo):
    """True si el título habla de un llamado, resultado, conversión o canje."""
    t = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode().lower()
    return any(c in t for c in CLAVES_LICITACION)
```

Uso:
```python
from mercado_ar import mecon
df = mecon.noticias("finanzas", paginas=2)
df[df["titulo"].map(mecon.es_licitacion)]
```

## 4. Qué cambió respecto del instructivo (y por qué)

| Instructivo                                   | Acá                                              |
|-----------------------------------------------|--------------------------------------------------|
| `@dataclass Noticia` + `a_dataframe()`        | Devuelve directo un DataFrame, como las demás fuentes |
| `Session` con `urllib3.Retry` (3 reintentos)  | Sin reintentos: mismo criterio que el resto de la librería. Se agregan si hacen falta |
| Loguear warning si una página no tiene noticias | `warnings.warn` y corta, tal como pedía         |

Se mantuvo: timeout de 20 s, pausa de 1 s entre páginas, deduplicado por URL, fechas con zona
horaria, `desde` para cortar antes, y `es_licitacion` sin distinguir mayúsculas ni acentos.

Para dejarlo igual que el instructivo, agregá `Retry` en `get_html`; es un cambio de unas 5 líneas.

## 5. Tests (`tests/test_mecon.py`)

Guardá el HTML real de `finanzas` y `economia` (página 0) como fixtures en `tests/fixtures/`
(`finanzas_p0.html`, `economia_p0.html`). Con ellos, sin red:

```python
def test_pagina_de_finanzas(monkeypatch):
    html = (Path(__file__).parent / "fixtures" / "finanzas_p0.html").read_text(encoding="utf-8")
    items = mecon._parsear(html)
    assert len(items) == 16
    assert all(i["url"].startswith("https://www.argentina.gob.ar/noticias/") for i in items)
    assert all(i["titulo"] for i in items)
    assert len({i["url"] for i in items}) == 16            # sin duplicados


def test_pagina_vacia_avisa_y_corta(monkeypatch):
    monkeypatch.setattr(mecon, "get_html", lambda url, params=None: "<html></html>")
    with pytest.warns(UserWarning):
        assert mecon.noticias(paginas=3).empty


def test_es_licitacion():
    assert mecon.es_licitacion("LLAMADO A LICITACIÓN de instrumentos del Tesoro")
    assert not mecon.es_licitacion("Informe de recaudación")
```
Para que los tests no esperen 1 s por página: `monkeypatch.setattr(mecon.time, "sleep", lambda s: None)`.

Un test de integración con red (marcado `@pytest.mark.network`) puede pedir `paginas=2` y
verificar hasta 32 noticias en orden descendente, y que `desde` corta antes.

## 6. Uso desde otros módulos

`tesoro.py` (guía `05`) reutiliza `mecon.noticias("finanzas", ...)` para obtener las URLs de las noticias
"Resultado de la licitación…" y leer sus tablas. Por eso `noticias` devuelve la columna `url` con la ruta completa.
Las noticias de **conversión** (ej. LELINK) tienen tablas distintas: no traen VN en circulación, pero **sí tickers**, `VNO Adjudicado` y una fila `VNO RESCATADO TOTAL` (se parsean en `tesoro.parsear_conversion`, ver `05` §4).

## 7. Checklist
- [ ] `get_html` en `_util.py`
- [ ] `mecon.py` con `noticias` y `es_licitacion`
- [ ] `beautifulsoup4` en las dependencias de `pyproject.toml`
- [ ] Fixtures HTML en `tests/fixtures/` y tests en `tests/test_mecon.py`
