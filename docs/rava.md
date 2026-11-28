# `rava`: dólar MEP, dólar CCL y riesgo país

Series diarias tomadas del sitio de Rava Bursátil.

> ⚠️ Es un endpoint **no oficial** de rava.com: puede cambiar o dejar de responder sin aviso.

```python
from mercado_ar import rava

mep = rava.serie("dolar_mep", desde="2026-01-01")
riesgo = rava.serie("riesgo_pais")          # último año
```

## `serie(nombre, desde=None, hasta=None)`

Devuelve un DataFrame con `fecha` y `valor` (ver [convenciones](README.md#convenciones-comunes)). `valor` es el **cierre** del día. Además trae las columnas `apertura`, `maximo` y `minimo`. Si no pasás `desde`, trae el último año.

| `nombre` | Símbolo en Rava | Unidad |
|---|---|---|
| `dolar_mep` | `DOLAR MEP` | ARS por USD |
| `dolar_ccl` | `DOLAR CCL` | ARS por USD |
| `riesgo_pais` | `RIESGO PAIS` | puntos básicos |

## Para tener en cuenta

- El histórico de Rava empieza el 29-12-2017.
- El endpoint no acepta rango de fechas: la librería pide de más y después recorta al rango pedido. Por eso un `desde` muy viejo descarga más datos.
- Un `nombre` que no está en la tabla da `KeyError`.

## Fuente

```
GET https://mercado.rava.com/api/prices/historico/ind/{SIMBOLO}?dias={N}
```

`N` cuenta ruedas, no días de calendario. La fecha viene como `2026-10-05T00:00:00.000Z`: es la fecha local, así que se usan los primeros 10 caracteres (convertirla a hora de Buenos Aires correría la fecha un día).
