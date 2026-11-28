# `bcra`: Estadísticas Monetarias del BCRA

Series diarias de la API oficial del Banco Central (Estadísticas Monetarias, versión 4.0). Es pública y no pide clave.

```python
from mercado_ar import bcra

a3500 = bcra.serie("a3500", desde="2026-01-01")
tamar = bcra.serie("tamar_tna", desde="2026-01-01", hasta="2026-06-30")
```

## `serie(nombre, desde=None, hasta=None)`

Devuelve un DataFrame con `fecha` y `valor` (ver [convenciones](README.md#convenciones-comunes)). Si no pasás `desde`, trae el último año.

| `nombre` | Variable del BCRA | Qué es | Unidad |
|---|---:|---|---|
| `a3500` | 5 | Tipo de cambio mayorista de referencia (Com. A 3500) | ARS por USD |
| `tamar_tna` | 44 | TAMAR de bancos privados, nominal anual | % TNA |
| `tamar_tea` | 45 | TAMAR de bancos privados, efectivo anual | % TEA |
| `repos_1d_monto` | 151 | Pases entre terceros a 1 día, monto | millones de ARS |
| `repos_1d_tasa` | 150 | Pases entre terceros a 1 día, tasa | % TNA |
| `reservas` | 1 | Reservas internacionales | millones de USD |
| `compras_divisas` | 78 | Variación de reservas por compra de divisas | millones de USD |

El diccionario `bcra.SERIES` tiene la misma tabla (nombre → número de variable).

## Para tener en cuenta

- `compras_divisas` es una **aproximación** a las compras del BCRA en el MULC: el BCRA no publica una variable con ese nombre.
- `repos_1d_monto` son pases **entre terceros**; no es el stock de pases del BCRA.
- El último dato suele tener 1 o 2 días hábiles de rezago.
- La API devuelve como máximo 3000 datos por pedido (unos 12 años de días hábiles). Si el rango los supera, `serie` lanza un `ValueError`: partí el pedido en tramos.
- Un `nombre` que no está en la tabla da `KeyError`.

## Fuente

```
GET https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/{variable}?desde=YYYY-MM-DD&hasta=YYYY-MM-DD&limit=3000
```

La API devuelve los datos de más nuevo a más viejo; la librería los ordena. El listado completo de variables está en `GET https://api.bcra.gob.ar/estadisticas/v4.0/monetarias`: si necesitás otra serie, podés llamar a la API con ese mismo formato.
