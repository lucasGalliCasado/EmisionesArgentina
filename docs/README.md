# Documentación de `mercado_ar`

Referencia de cada módulo de la librería. Para instalarla y ver un ejemplo rápido, leé el [README principal](../README.md).

| Módulo | Para qué sirve | Fuente | Página |
|---|---|---|---|
| `tesoro` | VN en circulación de cada instrumento del Tesoro e historial de licitaciones | Excel de colocaciones y noticias de argentina.gob.ar | [tesoro.md](tesoro.md) |
| `tickers` | Pasa el nombre de un instrumento, tal como figura en los Excel del Tesoro, a su ticker | Reglas propias | [tickers.md](tickers.md) |
| `bcra` | Series monetarias: A3500, TAMAR, pases, reservas, compras de divisas | API oficial del BCRA | [bcra.md](bcra.md) |
| `rava` | Dólar MEP, dólar CCL y riesgo país | Rava (no oficial) | [rava.md](rava.md) |
| `a3` | Volumen de Forex/MULC, spot del BNA y calendario de licitaciones | A3 Mercados y CEM de Matbarofex (no oficial) | [a3.md](a3.md) |
| `mecon` | Listado de noticias del Ministerio de Economía | argentina.gob.ar (scraping) | [mecon.md](mecon.md) |
| `derivadas` | Brecha entre dos series | Calculada | [derivadas.md](derivadas.md) |

## Convenciones comunes

**Series de tiempo.** Las funciones que devuelven una serie (`bcra.serie`, `rava.serie`, `a3.volumen_forex`, `a3.bna_historico`) devuelven un `pandas.DataFrame` con:

- `fecha`: `datetime64`, sin zona horaria;
- `valor`: `float`;
- orden ascendente, sin fechas repetidas (si una fecha viene dos veces se queda la última);
- solo los días con dato: no se rellenan fines de semana ni feriados.

Algunas fuentes agregan columnas extra; cada página las detalla.

**Fechas de entrada.** Los parámetros `desde` y `hasta` aceptan un string `'YYYY-MM-DD'`, un `date` o un `datetime`. Si no pasás `hasta` se usa hoy; si no pasás `desde`, cada función tiene su valor por defecto (en general, un año atrás).

**Sin estado.** La librería no usa caché ni guarda nada en disco: cada llamada vuelve a descargar los datos. Si vas a reutilizar un resultado, guardalo en una variable.

**Errores.** La librería no atrapa los errores de las fuentes:

- si una fuente responde con error, sube el `requests.HTTPError` tal cual;
- un nombre de serie que no existe da `KeyError`;
- si pedís un rango que supera el límite de una fuente, recibís un `ValueError` que lo explica.

**Avisos.** Cuando un dato viene con un problema que la librería puede resolver (por ejemplo, una fecha imposible en un Excel), lo corrige o lo descarta y emite un `UserWarning` que lo explica. Para silenciarlos:

```python
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="mercado_ar")
```

**Credenciales.** Ninguna fuente pide clave ni registro.

**Fuentes no oficiales.** Salvo la API del BCRA, todas las fuentes son endpoints internos o páginas HTML que pueden cambiar sin aviso. Si una función deja de andar, lo más probable es que la fuente haya cambiado de formato.
