# `mecon`: noticias del Ministerio de Economía

Listado de noticias publicadas en argentina.gob.ar por la Secretaría de Finanzas o por el Ministerio de Economía. El módulo [`tesoro`](tesoro.md) lo usa para encontrar los resultados de licitaciones y conversiones.

> ⚠️ Se obtiene leyendo el HTML del sitio (no hay API). Un cambio en el diseño de la página puede romperlo.

```python
from mercado_ar import mecon

df = mecon.noticias("finanzas", paginas=3)
df[df["titulo"].map(mecon.es_licitacion)]
```

## `noticias(fuente="finanzas", paginas=1, desde=None)`

Devuelve un DataFrame con una fila por noticia, de la más nueva a la más vieja:

| Columna | Contenido |
|---|---|
| `fecha` | Fecha y hora de publicación, con zona horaria de Buenos Aires |
| `titulo` | Título de la noticia |
| `url` | Dirección completa de la noticia |

- **`fuente`:** `"finanzas"` (Secretaría de Finanzas: llamados y resultados de licitaciones, conversiones) o `"economia"` (todas las noticias del Ministerio, incluidas las de Finanzas).
- **`paginas`:** cuántas páginas del listado leer. Cada página tiene 16 noticias.
- **`desde`:** fecha mínima (`'YYYY-MM-DD'` o `date`). La descarga se corta al llegar a noticias más viejas, aunque falten páginas.

Entre página y página espera 1 segundo para no sobrecargar el sitio. Si una página viene vacía (porque se terminó el listado o porque cambió la estructura del sitio), emite un `UserWarning` y devuelve lo leído hasta ahí.

## `es_licitacion(titulo)`

Devuelve `True` si el título habla de un llamado a licitación, un resultado, una conversión, un canje o una segunda vuelta. No distingue mayúsculas ni acentos.

```python
mecon.es_licitacion("Resultado de la licitación de instrumentos del Tesoro")  # True
mecon.es_licitacion("Informe de recaudación")                                # False
```

## Fuente

| `fuente` | Listado |
|---|---|
| `finanzas` | `https://www.argentina.gob.ar/node/77983/noticias?page=N` |
| `economia` | `https://www.argentina.gob.ar/node/50691/noticias?page=N` |

La página 0 es la más reciente.
