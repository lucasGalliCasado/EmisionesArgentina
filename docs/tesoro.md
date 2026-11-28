# `tesoro`: VN en circulación de los instrumentos del Tesoro

Calcula cuánto valor nominal (VN) hay en circulación de cada instrumento del Tesoro Nacional (LECAP, BONCAP, BONCER, duales, LELINK, TAMAR, Bonares, etc.) a partir de lo que publica el Ministerio de Economía. También arma el historial de resultados de licitación.

> ⚠️ Los resultados son **estimaciones reconstruidas** a partir de publicaciones públicas, no un dato oficial. Solo son exactos para los instrumentos que amortizan todo al vencimiento (ver [Limitaciones](#limitaciones)).

```python
from mercado_ar import tesoro

tesoro.circulacion_por_ticker("S29E7")                       # hoy
tesoro.circulacion_por_ticker("S29E7", fecha="2026-09-30")   # a una fecha pasada
todo = tesoro.circulacion_por_ticker()                       # una fila por instrumento
tesoro.historial_licitaciones(desde="2026-01-01")
```

## De dónde salen los datos

1. **Excel de "Colocaciones de deuda"** ([argentina.gob.ar](https://www.argentina.gob.ar/economia/finanzas/deudapublica/colocacionesdedeuda)). Hay uno por año desde 2020, con todo lo emitido y lo dado de baja en canjes. Se publican con rezago: cada archivo tiene una **fecha de corte**. La librería usa el más reciente de cada año.
2. **Noticias "Resultado de la licitación…" y "…conversión…"** de la Secretaría de Finanzas. Cubren lo que pasó después del corte del Excel. Las de licitación publican además el *VNO Total en Circulación* de cada instrumento licitado, que la librería usa como control.

Todo se descarga y se lee en memoria: no se guarda nada en disco.

## Cómo se calcula

Cada alta, baja, licitación o conversión es una fila de un **libro de movimientos** con su fecha de liquidación. La circulación de un instrumento a una fecha es la suma de sus movimientos hasta esa fecha:

```
circulación = emitido + otras − bajas + posterior

emitido   = VN colocado en las hojas Bonos y Letras + VN nuevo entregado en conversiones   (Excel)
otras     = VN de la hoja "Otras Operaciones"                                             (Excel)
bajas     = "Valor a dar de baja" de los canjes, restado al instrumento que se rescata     (Excel)
posterior = movimientos que liquidan después del corte del Excel                          (noticias)
              licitación  → + VNO adjudicado
              conversión  → + lo adjudicado a los instrumentos nuevos, − lo rescatado al viejo
```

- Las **Letras ISP** (colocaciones intra sector público) se informan aparte y no suman a la circulación.
- La **fecha de liquidación** de una noticia es su fecha más 2 días hábiles (solo saltea fines de semana).
- Los montos están en **millones de la moneda de origen**: una LELINK con 774 son USD 774 millones. No se convierte entre monedas.
- Los instrumentos se agrupan por ticker (ver [`tickers`](tickers.md)). Si un instrumento no tiene ticker, se agrupa por su nombre canónico.

## Funciones

### `circulacion_por_ticker(ticker=None, anios=None, fecha=None, vencimiento_desde=date(2025, 1, 1))`

La función principal. Devuelve una fila por instrumento, ordenada por vencimiento.

| Parámetro | Uso |
|---|---|
| `ticker` | Un ticker (no distingue mayúsculas). Sin `ticker`, devuelve todos los instrumentos. |
| `fecha` | Circulación a esa fecha: solo cuentan los movimientos liquidados hasta entonces. Sin `fecha`, todo lo conocido. |
| `vencimiento_desde` | Deja afuera los instrumentos que vencieron antes. `None` para incluirlos todos. |
| `anios` | Lista de años de Excel a cargar, por ejemplo `[2025, 2026]`. Es más rápido, pero los instrumentos emitidos en años no cargados quedan incompletos. |

| Columna | Contenido |
|---|---|
| `ticker` | Ticker del instrumento, o vacío si no tiene. |
| `motivo_sin_ticker` | Por qué no tiene ticker (ver [`tickers.motivo_sin_ticker`](tickers.md#motivo_sin_tickernombre-leynone)). |
| `instrumento` | Nombre como figura en el Excel (o la descripción de la noticia). |
| `vencimiento` | Fecha de vencimiento. |
| `estado` | `"Vigente"` o `"Vencido"`, respecto de hoy o de `fecha`. |
| `moneda_origen` | Moneda del VN según el Excel: `ARP` (pesos), `UCP` (pesos ajustados por CER) o `USD`. |
| `emitido_mm`, `otras_mm`, `bajas_mm` | Componentes que salen del Excel. |
| `posterior_mm` | Movimientos posteriores al corte del Excel, sacados de las noticias. |
| **`circulacion_calculada_mm`** | VN en circulación calculado. |
| `amortiza_al_vencimiento` | `True` si amortiza todo al vencimiento: solo para esos el cálculo es exacto. |
| `corte_excel` | Fecha de corte del Excel más reciente. |
| `circulacion_informada_mm`, `fecha_informada` | Último *VNO Total en Circulación* publicado por el Ministerio para ese ticker, y la fecha de esa noticia. |
| `fuente` | `"excel"`, o `"noticias"` si el instrumento se emitió después del corte y todavía no figura en ningún Excel. |

Si pedís un `ticker` que no aparece, lanza un `ValueError` que explica las causas posibles. Las bajas de canjes que no encuentran el instrumento que dan de baja no se muestran como filas: quedan en `resultado.attrs["bajas_sin_alta"]`.

**Cómo controlar el resultado:** compará `circulacion_calculada_mm` con `circulacion_informada_mm`. Si coinciden, el cálculo cierra con lo publicado por el Ministerio. Si no, `movimientos()` muestra de dónde sale cada número.

```python
df = tesoro.circulacion_por_ticker()
bullet = df[df["amortiza_al_vencimiento"] != False]           # los que tienen cálculo exacto
control = bullet.dropna(subset=["circulacion_informada_mm"])
control["diferencia"] = control["circulacion_calculada_mm"] - control["circulacion_informada_mm"]
```

### `historial_licitaciones(desde=None, paginas=10)`

Una fila por instrumento y licitación, sacada de las noticias de resultados. Incluye las licitaciones por efectivo que vienen en la misma noticia que una conversión.

| Columna | Contenido |
|---|---|
| `ticker`, `ticker_origen` | Ticker y de dónde salió: `"noticia"` (lo trae la noticia) o `"derivado"` (se armó a partir de la descripción). |
| `descripcion`, `grupo` | Descripción del instrumento y grupo de la tabla (ej. "LECAPs"). |
| `fecha` | Fecha de la noticia (hora de Buenos Aires, sin zona horaria, lista para exportar a Excel). |
| `vencimiento`, `moneda` | Vencimiento y moneda (`ARS` o `USD`). |
| `vno_ofertado`, `vno_adjudicado`, `ve_adjudicado` | VN ofertado, VN adjudicado y valor efectivo adjudicado, en millones. |
| `precio_corte` | Precio de corte por cada 1.000 de VN. |
| `tirea` | TIREA como proporción (`0.2747` = 27,47 %). |
| `vn_circulacion` | VNO total en circulación publicado. |
| `url` | Noticia de origen. |

`desde` corta la lectura al llegar a noticias más viejas y `paginas` limita cuántas páginas del listado se leen (16 noticias cada una).

### `movimientos(anios=None)`

El libro de movimientos completo: una fila por movimiento, con `fecha_liquidacion`, `clave`, `ticker`, `concepto`, `delta_mm`, `fuente` y `url`.

`concepto` puede ser:

- `colocacion`, `otras`, `isp` o `baja`, si sale del Excel;
- `licitacion` o `conversion`, si sale de las noticias.

`fuente` indica la hoja del Excel o que vino de una noticia, cuya dirección está en `url`. `attrs["corte"]` guarda la fecha del Excel más reciente.

Sirve para auditar un número: la suma de `delta_mm` de un instrumento, sin las filas `isp` y hasta una fecha, es su circulación a esa fecha.

### `colocaciones(anios=None)`

Todas las operaciones de los Excel, una fila por operación, con `hoja`, `tipo_hoja`, `instrumento`, `ticker`, `motivo_sin_ticker`, `vencimiento`, `fecha_colocacion`, `vn_mm`, `moneda_origen`, `amortizacion`, `baja_instrumento`, `baja_ticker`, `baja_vn_mm` y `anio_archivo`. `attrs["corte"]` guarda la fecha del Excel más reciente.

### `circulacion_excel(col, fecha=None)`

Circulación por instrumento usando solo los Excel, sin noticias. `col` es el resultado de `colocaciones()`. Sirve para reutilizar una descarga: llamás a `colocaciones()` una vez y calculás a varias fechas.

```python
col = tesoro.colocaciones()
junio = tesoro.circulacion_excel(col, fecha="2026-06-30")
```

### Diagnóstico

- **`instrumentos_sin_ticker(anios=None)`:** instrumentos del Excel sin ticker, con el motivo y lo que mueven. Si un ticker que conocés no aparece, buscalo acá.
- **`bajas_sin_alta(anios=None)`:** bajas de canjes cuyo instrumento no aparece emitido en los Excel cargados. Suele pasar con instrumentos anteriores a 2020, o con el mismo instrumento escrito de dos formas distintas.

## Limitaciones

**Exactitud**

- **Solo es exacta para instrumentos que amortizan todo al vencimiento** (LECAP, BONCAP, BONCER cero cupón, duales, TZV…). En los bonos que amortizan en cuotas (Bonares, Globales) no se descuentan las amortizaciones parciales: filtrá con `amortiza_al_vencimiento`.
- Un instrumento vencido conserva lo que había en circulación al vencer; no baja a cero.

**Movimientos posteriores al corte del Excel**

- Los canjes posteriores al corte que no tienen noticia de conversión no se incorporan hasta el Excel siguiente. Tampoco se ven los canjes entre el Tesoro y el BCRA.
- Lo posterior al corte se asigna por ticker: un instrumento sin ticker no recibe movimientos de las noticias.

**Fechas**

- La fecha de liquidación ignora feriados.
- Las segundas vueltas de licitación no se verificaron en particular.

**Rendimiento**

- Cada llamada descarga todos los Excel y las noticias, y tarda decenas de segundos.
- Para consultar muchos tickers, llamá una vez sin `ticker` y filtrá el DataFrame.

**Fuentes**

- Todo sale de leer páginas y archivos de argentina.gob.ar. Un cambio en el HTML, en los nombres de las hojas o columnas, o en el nombre de los archivos puede romper la lectura.
- Se leen hasta `paginas=10` páginas de noticias, unas 160 noticias.

**Alcance**

- No cubre precios ni rendimientos de mercado, deuda provincial ni del BCRA (LELIQ, BOPREAL), letras intransferibles, préstamos ni Excel anteriores a 2020.
