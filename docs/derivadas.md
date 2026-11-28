# `derivadas`: series calculadas

Cuentas entre series que ya trajiste con otros módulos. No descarga nada.

## `brecha(num, den)`

Devuelve un DataFrame con `fecha` y `valor`, donde `valor = (num / den − 1) × 100`, en %.

- `num` y `den` son DataFrames con columnas `fecha` y `valor`, como los que devuelven `bcra.serie`, `rava.serie` o `a3.bna_historico`.
- Solo quedan las fechas que están en **las dos** series; no se rellena ningún hueco.
- Las fechas en que `den` vale 0 se descartan.

```python
from mercado_ar import bcra, rava, a3, derivadas

a3500 = bcra.serie("a3500", desde="2026-01-01")
mep   = rava.serie("dolar_mep", desde="2026-01-01")
ccl   = rava.serie("dolar_ccl", desde="2026-01-01")

derivadas.brecha(mep, a3500)                            # brecha MEP vs. mayorista
derivadas.brecha(ccl, a3500)                            # brecha CCL vs. mayorista
derivadas.brecha(ccl, mep)                              # canje (CCL vs. MEP)
derivadas.brecha(a3.bna_historico("2026-01-01"), a3500) # BNA vs. mayorista
```
