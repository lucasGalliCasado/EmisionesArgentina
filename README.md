# mercado_ar

Librería de Python que trae datos del mercado argentino a DataFrames de pandas. Tiene un módulo por fuente, no usa servidor ni caché y **no guarda nada en disco**: todo, incluidos los Excel, se lee en memoria.

El módulo principal es **`tesoro`**: calcula el **valor nominal (VN) en circulación de cada instrumento del Tesoro Nacional** (LECAP, BONCAP, BONCER, duales, LELINK, etc.) a partir de las publicaciones del Ministerio de Economía. Los demás módulos traen series de mercado (BCRA, Rava, A3) y sirven de apoyo.

> ⚠️ **Antes de usarlo:** casi todas las fuentes son páginas web o endpoints **no oficiales** que pueden cambiar sin aviso. Los resultados de `tesoro` son **estimaciones reconstruidas** a partir de publicaciones públicas: no son un dato oficial. Leé la sección [Limitaciones](#limitaciones-de-tesoro) antes de usar los números para decidir algo.


---

## Instalación

Requiere Python ≥ 3.10 y Git.

### Para usar la librería

```bash
pip install git+https://github.com/lucasGalliCasado/EmisionesArgentina.git
```

O, en un `requirements.txt`:

```
mercado-ar @ git+https://github.com/lucasGalliCasado/EmisionesArgentina.git
```

Las dependencias (`requests`, `pandas`, `beautifulsoup4`, `lxml`, `openpyxl`) se instalan solas. Para comprobar que quedó bien:

```bash
python -c "from mercado_ar import tesoro"
```

### Para desarrollar

```bash
git clone https://github.com/lucasGalliCasado/EmisionesArgentina.git
cd EmisionesArgentina
python -m venv .venv
.venv\Scripts\activate          # Windows (en Linux/macOS: source .venv/bin/activate)
pip install -e .
```

---

## Uso rápido

```python
from mercado_ar import tesoro, bcra, rava, derivadas

# VN en circulación de un instrumento (en millones de su moneda)
tesoro.circulacion_por_ticker("S29E7")

# Lo mismo, a una fecha pasada
tesoro.circulacion_por_ticker("S29E7", fecha="2026-09-30")

# Todos los instrumentos que vencen desde 2025 (una fila por instrumento)
tesoro.circulacion_por_ticker()

# Resultados de licitaciones: VNO ofertado/adjudicado, precio de corte, TIREA
tesoro.historial_licitaciones(desde="2026-01-01")

# Series de mercado
a3500 = bcra.serie("a3500", desde="2026-01-01")
mep   = rava.serie("dolar_mep", desde="2026-01-01")
derivadas.brecha(mep, a3500)        # brecha MEP vs. A3500, en %
```

---

## `tesoro`: VN en circulación por instrumento

### Qué problema resuelve

El Ministerio no publica una tabla simple de "cuánto hay en circulación de cada ticker, hoy". La información está repartida en:

1. **Excel de "Colocaciones de deuda"** ([argentina.gob.ar](https://www.argentina.gob.ar/economia/finanzas/deudapublica/colocacionesdedeuda)): hay un archivo por año, con todo lo emitido y lo dado de baja en canjes. Se actualiza con rezago: cada archivo tiene una **fecha de corte**.
2. **Noticias de "Resultado de la licitación…" / "…conversión…"** de la Secretaría de Finanzas: cubren lo que pasó después del corte del Excel. Las noticias de licitación publican, además, el *VNO Total en Circulación* de los instrumentos licitados, que se usa como **control**.

`tesoro` junta las dos fuentes en un **libro de movimientos**, con una fila por alta, baja, licitación o conversión y su fecha de liquidación. La circulación es la suma de esos movimientos.

### Cómo calcula

```
circulacion = emitido + otras - bajas + posterior

emitido   = VN colocado en las hojas Bonos / Letras + VN nuevo entregado en Conversiones   (Excel)
otras     = VN de la hoja "Otras Operaciones"                                              (Excel)
bajas     = "Valor a dar de baja" de los canjes, imputado al instrumento que se rescata    (Excel)
posterior = movimientos con liquidación posterior al corte del Excel:                      (noticias)
              licitación  -> + VNO adjudicado
              conversión  -> + adjudicado a los instrumentos nuevos, − lo rescatado al instrumento viejo
```

- Las **Letras ISP** (intra sector público) se informan aparte y **no suman** a la circulación.
- **Liquidación** = fecha de la noticia + 2 días hábiles (solo saltea fines de semana).
- Los montos están en **millones de la moneda de origen** del instrumento: una LELINK con 774 son USD 774 M. No se convierte entre monedas.

### Tickers

Los Excel no traen tickers, solo nombres del tipo `BONCER/$/TASA CERO/31-05-2027`. El ticker (`TZXY7`) se arma con las reglas de [`mercado_ar/tickers.py`](mercado_ar/tickers.py), con un único punto de entrada, `tickers.ticker(nombre, ley=None)`:

- Para los nombres con barras (2021 en adelante), combina el tipo, la moneda, los indexadores (CER, TAMAR, BADLAR, dollar linked), el cupón, si es dual y la fecha de vencimiento. Tiene una tabla de casos especiales cargados a mano.
- Para los nombres largos del Excel 2020 (`BONO REP. ARGENTINA USD STEP UP 2030`), la columna *Legislación* (`ley`) distingue AL de GD.

Si un instrumento no tiene ticker, `ticker()` devuelve `None`, y `tickers.motivo_sin_ticker(nombre)` (también es la columna `motivo_sin_ticker` de los resultados) dice por qué:

| Motivo | Significa |
|---|---|
| `"Resolución 31-2021"`, `"DNU 164-2023"`, … | No cotiza; es la norma que lo crea (colocación directa o tenencia del sector público). |
| `"No cotiza"` | Letras intransferibles al BCRA, colocaciones a varios organismos y LEFI. |
| `"Sin regla"` | No hay regla confirmada para ese nombre. |
| `"Ticker ambiguo (junta vencimientos distintos)"` | La regla le daba el mismo ticker a bonos distintos y se anuló (ver Limitaciones). |

Sin ticker, el instrumento se identifica por su **nombre canónico**. La librería prefiere dejar un instrumento sin ticker antes que inventarle uno.

### Funciones públicas

| Función | Devuelve |
|---|---|
| `circulacion_por_ticker(ticker=None, anios=None, fecha=None, vencimiento_desde=date(2025,1,1))` | Una fila por instrumento con `ticker`, `motivo_sin_ticker`, `emitido_mm`, `otras_mm`, `bajas_mm`, `posterior_mm`, **`circulacion_calculada_mm`**, `amortiza_al_vencimiento`, `estado` (Vigente/Vencido), `corte_excel` y, de control, `circulacion_informada_mm` / `fecha_informada`. |
| `movimientos(anios=None)` | El libro de movimientos completo. Cada fila dice de dónde salió (hoja del Excel o URL de la noticia). |
| `colocaciones(anios=None)` | Todas las operaciones de los Excel, una fila por operación. `attrs["corte"]` tiene la fecha del Excel más reciente. |
| `circulacion_excel(col, fecha=None)` | La circulación según el Excel solo, sin noticias. |
| `historial_licitaciones(desde=None, paginas=10)` | Filas de las noticias de licitación: VNO ofertado/adjudicado, valor efectivo, precio de corte, TIREA, circulación informada. |
| `bajas_sin_alta(anios=None)` | Diagnóstico: bajas de canjes cuyo instrumento no aparece emitido. |
| `instrumentos_sin_ticker(anios=None)` | Diagnóstico: instrumentos sin regla de ticker, con lo que mueven. |

**Cómo controlar el resultado:** compará `circulacion_calculada_mm` con `circulacion_informada_mm`. Si coinciden, el cálculo cierra con lo que publicó el Ministerio. Si no coinciden, el libro de `movimientos()` muestra el origen de cada número.

### Alcance

**Cubre:**
- Instrumentos emitidos **desde 2020** que figuran en los Excel de colocaciones: letras y bonos en pesos (tasa fija, CER, TAMAR, BADLAR, duales), dollar linked y bonos en dólares.
- La circulación **hoy**, o a una **fecha pasada** con `fecha=`.
- Licitaciones y conversiones posteriores al corte del Excel, siempre que tengan noticia de "Resultado…".
- Historial de resultados de licitación (precios de corte, TIREA, montos).

**No cubre:**
- Precios de mercado, rendimientos de mercado ni cotizaciones secundarias.
- Conversión de monedas: para eso hay que combinar con `bcra.serie("a3500")`.
- Deuda de provincias, del BCRA (LEBAC/LELIQ/BOPREAL), letras intransferibles ni préstamos.
- Excel anteriores a 2020.
- Stock agregado por tipo de instrumento (boletín mensual de deuda): está pendiente.

### Limitaciones de `tesoro`

**Exactitud**
- **Solo es exacta para instrumentos que amortizan todo al vencimiento** (LECAP, BONCAP, BONCER cero cupón, duales, TZV…). Los **Bonares, Globales y demás bonos que amortizan en cuotas** muestran lo emitido neto de canjes, **sin descontar las amortizaciones parciales**: para esos el total **no es confiable**. Filtrá con la columna `amortiza_al_vencimiento`.
- Un instrumento **vencido** conserva lo que había en circulación al vencer: el número no baja a cero.
- **Canjes posteriores al corte del Excel que no tengan noticia de conversión** no se incorporan hasta que salga el próximo Excel.
- Lo posterior al corte se asigna **por ticker**. Un instrumento sin ticker no recibe movimientos de las noticias.
- La fecha de liquidación **ignora feriados**: un movimiento cercano a un feriado puede quedar asignado a un día antes.
- Las segundas vueltas de licitación no están verificadas específicamente.
- No incluye información de canjes entre el Tesoro y el BCRA, lo cual puede generar variaciones en el dato de los instrumentos involucrados hasta la publicación de las cifras actualizadas por parte del tesoro.

**Tickers**
- Las reglas se armaron a partir de ejemplos reales. Algunas salen de **un solo ejemplo**, están marcadas como "inferida" en el código y pueden fallar con un instrumento nuevo.
- Hay casos que **no tienen regla a propósito** y quedan sin ticker: nombres viejos de 2021-23 (`LETRA/CER/…`, `BONCER/1,1%/VTO …`), BONTE BADLAR de decreto, BONAR DUAL 2036, letras BCRA/varios.
- Los instrumentos que no cotizan no tienen ticker (`None`); la columna `motivo_sin_ticker` dice por qué.
- Si una regla le da el mismo ticker a bonos con vencimientos distintos (más de 7 días de diferencia), ese ticker se anula con un `UserWarning` y cada bono queda identificado por su nombre, para no sumar bonos distintos.
- Si un ticker existe pero no aparece, puede faltar una regla. Revisá `instrumentos_sin_ticker()`.

**Fuentes**
- Todo sale de **scraping de argentina.gob.ar**. Un cambio en el HTML de las noticias, en los nombres de las hojas o columnas del Excel, o en el formato de los nombres de archivo puede **romper el parseo**, en silencio o con un error.
- La lectura depende de convenciones observadas: encabezados detectados por texto ("Nombre del Instrumento"), un Excel por año (el de corte más reciente), fecha en el nombre del archivo y ticker entre paréntesis en las noticias.
- Las noticias se leen hasta `paginas=10` (unas 160 noticias). Si el Excel más reciente es muy viejo, pueden quedar licitaciones afuera.
- Usar `anios=[...]` acelera el cálculo, pero aparecen **bajas sin alta** de instrumentos emitidos en años no cargados, y la circulación de esos instrumentos queda incompleta.

**Rendimiento**
- **No hay caché**: cada llamada a `circulacion_por_ticker` vuelve a descargar todos los Excel (uno por año desde 2020) y las noticias. Tarda del orden de decenas de segundos. Si vas a consultar muchos tickers, llamá una vez sin `ticker` y filtrá el DataFrame.

---

## Otros módulos

| Módulo | Función | Qué trae | Fuente |
|---|---|---|---|
| `bcra` | `serie(nombre, desde, hasta)` | `a3500`, `tamar_tna`, `tamar_tea`, `repos_1d_monto`, `repos_1d_tasa`, `reservas`, `compras_divisas` | API oficial del BCRA (v4.0) |
| `rava` | `serie(nombre, desde, hasta)` | `dolar_mep`, `dolar_ccl`, `riesgo_pais` | Rava ⚠️ no oficial |
| `a3` | `volumen_forex`, `bna_spot`, `bna_historico`, `licitaciones` | Volumen Forex/MULC, spot BNA, calendario de licitaciones | A3 / CEM Matbarofex ⚠️ no oficial |
| `mecon` | `noticias(fuente, paginas, desde)` | Listado de noticias del Ministerio de Economía | argentina.gob.ar ⚠️ scraping |
| `derivadas` | `brecha(num, den)` | `(num / den − 1) × 100`, alineado por fecha | — |

Las series devuelven las columnas `fecha` (datetime) y `valor` (float), en orden ascendente, sin fechas repetidas y sin rellenar fines de semana ni feriados. `desde` y `hasta` aceptan `'YYYY-MM-DD'` o `date`. Ninguna fuente pide credenciales. Si una fuente responde con error, la librería no lo atrapa: el error de HTTP sube tal cual.

**Unidades:** A3500, dólares y spot BNA en ARS por USD; TAMAR y repo en % anual; reservas y compras en millones de USD; repos (monto) en millones de ARS; riesgo país en puntos básicos.

**Pendientes por confirmar:** la unidad del volumen de Forex de A3 y qué cotización del BNA (comprador, vendedor o promedio) es el spot del CEM. `a3.licitaciones()` devuelve todo el calendario del año, no solo los eventos próximos. El último dato del BCRA suele tener 1-2 días de rezago; `compras_divisas` es una proxy del MULC y `repos_1d_monto` son pases entre terceros.

Referencia completa de cada módulo en [`docs/`](docs/README.md).

---

## Tests

Viven en `tests/` y corren **sin red**: reemplazan `get_json` / `get_html` / `get_bytes` con `monkeypatch` y usan respuestas guardadas en `tests/fixtures/`.

```bash
pip install -e . pytest
pytest
```

Los fixtures de BCRA, Rava, CEM y A3 son respuestas reales de cada endpoint, capturadas el 27/11/2026 y recortadas a octubre de 2026 (cada JSON lo aclara en su campo `_nota`). Si una fuente cambia de formato, conviene capturar una respuesta nueva y actualizar el fixture.

---

## Licencia

[MIT](LICENSE).

---

## Aviso y descargo de responsabilidad

Proyecto personal, sin relación con el Ministerio de Economía, el BCRA ni los demás proveedores de datos. Los datos se usan tal como se publican y los cálculos pueden tener errores. **No es asesoramiento financiero.**

**Descargo de responsabilidad:** esta librería se ofrece "tal cual", sin garantía de ningún tipo, explícita ni implícita, sobre su exactitud, integridad, actualidad o adecuación a un fin determinado. La información que produce puede ser incorrecta, incompleta o estar desactualizada, ya sea por errores del programa, por cambios en las fuentes o por errores en los datos publicados. **El autor no se hace responsable por decisiones de inversión, financieras ni de ningún otro tipo que se tomen a partir de la información que entregue este programa, ni por las pérdidas o daños, directos o indirectos, que de ellas resulten.** Quien use la librería lo hace bajo su propio riesgo y es responsable de verificar los datos en las fuentes oficiales antes de usarlos.
