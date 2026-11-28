# `tickers`: del nombre del Excel al ticker

Los Excel de colocaciones del Tesoro no traen tickers: identifican cada instrumento con un nombre como `BONCER/$/TASA CERO/31-05-2027`. Este módulo arma el ticker (`TZXY7`) a partir de ese nombre. [`tesoro`](tesoro.md) lo usa para agrupar las operaciones de cada instrumento.

```python
from mercado_ar import tickers

tickers.ticker("LECAP/$/29-01-2027")                             # 'S29E7'
tickers.ticker("BONCER/$/TASA CERO/31-05-27")                    # 'TZXY7'
tickers.ticker("BONO REP. ARGENTINA USD STEP UP 2030", ley="EXT") # 'GD30'
tickers.ticker("LETRA/U$S/BCRA/07-01-2031")                      # None
tickers.motivo_sin_ticker("LETRA/U$S/BCRA/07-01-2031")           # 'No cotiza'
```

## Funciones

### `ticker(nombre, ley=None)`

Devuelve el ticker, o `None` si el instrumento no tiene ticker o no hay una regla confirmada para él. La librería prefiere devolver `None` antes que inventar un ticker.

- **`nombre`:** como figura en la columna "Nombre del Instrumento" del Excel. Acepta las variantes de escritura que aparecen en los distintos años: fechas `31-05-2027`, `31-05-27`, `16-6-2023` o `30/10/2026`, la marca de reapertura `( R )` y espacios de más.
- **`ley`:** `"ARG"` o `"EXT"`, de la columna "Legislación" del Excel 2020. Solo hace falta para los nombres largos de ese año, para distinguir un Bonar (`AL30`) de un Global (`GD30`). Si no se pasa, se asume ley local.

### `motivo_sin_ticker(nombre, ley=None)`

Explica por qué `ticker(nombre)` es `None`. Si el instrumento tiene ticker, devuelve `None`.

| Motivo | Significa |
|---|---|
| `"Resolución 31-2021"`, `"DNU 164-2023"`, … | No cotiza en el mercado secundario (colocación directa o tenencia del sector público). El texto es la norma que lo crea. |
| `"No cotiza"` | Letras intransferibles al BCRA, colocaciones a varios organismos y LEFI. |
| `"Sin regla"` | No hay una regla confirmada para ese nombre. |

### `clave_nombre(nombre)`

Devuelve una versión canónica del nombre, que sirve para reconocer que dos textos son el mismo instrumento. Ignora mayúsculas, tildes, espacios de más, `( R )`, `***` y el formato de la fecha.

```python
tickers.clave_nombre("LECER /$/CER/16-6-2023 ( R )") == tickers.clave_nombre("LECER/$/CER/16-06-2023")  # True
```

## Reglas

Los nombres de 2021 en adelante tienen la forma `TIPO/moneda/características/dd-mm-aaaa`. El ticker se arma con el tipo, la moneda, los indexadores (CER, TAMAR, BADLAR, dollar linked), el cupón, si es dual y el vencimiento.

En las reglas, el mes va con una letra: **E** ene · **F** feb · **M** mar · **A** abr · **Y** may · **J** jun · **L** jul · **G** ago · **S** sep · **O** oct · **N** nov · **D** dic. `dd` es el día, `a` el último dígito del año y `aa` los dos últimos.

| Instrumento | Regla | Ejemplo |
|---|---|---|
| LECAP (tasa fija) | `S` + dd + mes + a | `S29E7` |
| Letra TAMAR | `M` + dd + mes + a | `M30A7` |
| LECER (CER) | `X` + dd + mes + a | `X30J6` |
| LELINK (dollar linked) | `D` + dd + mes + a | `D30O6` |
| BONCAP cero cupón | `T` + dd + mes + a | `T15E7` |
| Bono TAMAR | `TM` + mes + aa | `TMF27` |
| Bono BADLAR | `TB` + aa | `TB27` |
| BONCER con cupón | `TX` + aa | `TX26` |
| BONCER cero cupón | `TZX` + mes + a; en junio, `TZX` + aa | `TZXY7`, `TZX27` |
| BONTE en dólares cero cupón (dollar linked) | `TZV` + mes + a; en junio, `TZV` + aa | `TZVD8`, `TZV27` |
| Bono en pesos con cupón fijo | `T` + mes + aa + `P` | `TY27P` |
| Dual con dos indexadores | `T` + indexadores en el orden del nombre + mes + a | `TXMD9` (CER o TAMAR) |
| BONCAP dual / BONTE tasa dual | `TT` + mes + aa | `TTD26` |
| Bono en dólares con cupón (Bonar) | `A` + mes + aa | `AO27` |

Los nombres largos del Excel 2020 (`BONO REP. ARGENTINA USD STEP UP 2030`, `BONO DEL TESORO … AJUSTE POR C.E.R. …`, `(PR 17)`) se reconocen por frase. Los Globales llevan `GD` (dólares) o `GE` (euros) y los Bonares `AL`, con la excepción de `AE38`.

Algunos tickers de BYMA no se pueden deducir del nombre porque el número refleja el orden de emisión (`T2X5`, `T4X5`, `TDE25`, …). Esos están cargados a mano en `tickers.CASOS_ESPECIALES`.

## Casos sin ticker a propósito

- Nombres de 2021-2023 cuyo segundo campo no es una moneda: `LETRA/CER/…`, `LETRA/VAR 3%/…`, `BONCER/1,1%/VTO …`.
- LEPASE (letras a tasa de política monetaria de 2021).
- BONAR DUAL 2036 y otros duales en dólares.
- Letras intransferibles al BCRA, colocaciones a varios organismos y LEFI.
- Instrumentos de colocación directa listados en `tickers.SIN_TICKER`.

## Confiabilidad

Las reglas se armaron a partir de 78 pares nombre → ticker reales (`tests/fixtures/nombre_a_ticker.txt`) y de los nombres de los Excel 2020-2026. Algunas reglas salen de un solo ejemplo y están marcadas como "inferida" en el código: pueden fallar con un tipo de instrumento nuevo. Si encontrás un ticker mal armado, el arreglo es agregar el caso al archivo de ejemplos y ajustar la regla.
