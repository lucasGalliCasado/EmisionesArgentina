# 05 · Montos emitidos y en circulación de instrumentos del Tesoro

**Módulo:** `mercado_ar/tesoro.py` (+ `tickers.py`) · Estado: **implementado y probado** (18 tests) y validado contra datos reales
el 2026-10-22. El código vigente está en `mercado_ar_lib/mercado_ar/`; esta guía explica el porqué. Depende de `04_noticias_mecon.md`
(listado de noticias) y de `_util.py` de `00`.

**Objetivo:** `circulacion_por_ticker("S29E7")` → cuánto VN **total** hay hoy en circulación de ese instrumento (no solo lo de la
última licitación). **Regla: nada se descarga a disco**: los Excel se leen en memoria (`get_bytes` devuelve bytes, sin caché).

## 1. Cómo se calcula

```
circulacion = emitido + otras - bajas + posterior
emitido  = Σ VN en hojas Bonos / Letras  +  Σ VN nuevo entregado en "Conversiones"
otras    = Σ VN en "Otras Operaciones"
bajas    = Σ "Valor a dar de baja", imputado al instrumento DADO DE BAJA (no al nuevo)
posterior= cambios con liquidación > corte del Excel, leídos de las noticias:
           licitación: + VNO adjudicado · conversión: + adjudicado a los nuevos, − "VNO RESCATADO TOTAL" al viejo
Letras ISP (intra sector público): columna aparte, no entra en la circulación.
```
- **Corte** = fecha del nombre del Excel más reciente (hoy 30-09-2026). **Liquidación** = licitación + 2 días hábiles (solo fines de semana; ignora feriados).
- Montos en **millones de la moneda de origen** (LELINK 774 = USD 774 M).
- **Exacta solo para instrumentos que amortizan íntegramente al vencimiento** (LECAP, BONCAP, BONCER cero, duales…). Bonares y Globales
  amortizan en cuotas: la columna `amortiza_al_vencimiento` lo marca y el total no es confiable en esos casos.

## 2. Clave: el ticker (`tickers.py`)

Ningún Excel trae tickers; el nombre es p. ej. `BONCER/$/TASA CERO/31-05-2027`. `tickers.ticker(nombre, ley=None)` lo convierte con reglas
armadas a partir de 78 ejemplos de Lucas (`tests/fixtures/nombre_a_ticker.txt`, todos pasan). Devuelve `None` si no hay regla o no está confirmado.

Letras de mes: **E F M A Y J L G S O N D**. Reglas principales:

| Nombre | Ticker |
|---|---|
| LECAP / LECER / LELINK `dd-mm-aaaa` | `S` / `X` / `D` + dd + mes + último dígito del año (`S29E7`) |
| BONCAP tasa fija | `T` + dd + mes + dígito (`T15E7`) |
| BONCAP TAMAR (o `BONO/$/TAMAR+…`) | `TM` + mes + aa (`TMF27`) |
| BONCAP DUAL / TASA DUAL | `TT` + mes + aa (inferida, 1 ejemplo) |
| BONCER DUAL | `TXM` + mes + dígito (`TXMD9`) |
| BONCER TASA CERO | `TZX` + (aa si es junio, si no mes + dígito) (`TZX27`, `TZXY7`) |
| BONCER con cupón | `TX` + aa (`TX26`) |
| BONTE DUAL (TAMAR o DLK) | `TMV` + mes + dígito (inferida) |
| BONTE/BONAR USD con cupón, o BONAR | `A` + mes + aa (`AO27`, `AN29`) |
| BONTE USD cero cupón ("paga en pesos") | `TZV` + igual regla que TZX (`TZVD8`) |
| BONTE $ BADLAR | `TB` + aa (con "Decr." → sin ticker) |
| BONTE $ tasa fija | `T` + mes + aa (`TO26`); excepciones a mano: 23-05-2027 → `TY27P`, 30-05-2030 → `TY30P` |
| Nombres largos (CER, tasa fija, BADLAR, `(PR 17)`) | por frase (ver `_largo`) |
| Globales / Bonares | `GD`/`GE` (ley EXT) o `AL`/`AE38` (ley local) + aa; la ley sale de la columna "Legislación" del Excel 2020 |

**Lecciones aprendidas (por qué hay tests de variantes):**
- El mismo bono aparece con redacciones distintas según el año: `31-05-27` (año de **2 dígitos**, Excel 2025) y `31-05-2027`; también `16-6-2023` (**mes de 1 dígito**) y `30/10/2026` (**barras**). `_util.fechas_en` / `fechas_a_guiones` leen todas; el separador tiene que ser el mismo en las dos posiciones (si no, `TAMAR+3/29-06-2029` se lee como la fecha `3/29-06`). Si una regex de fecha no acepta una variante, el instrumento se queda sin ticker y su emisión se parte en dos filas.
- Nombres viejos (2021-23) cuyo segundo campo no es una moneda (`LETRA/CER/..`, `LETRA/VAR 3%/..`, `BONCER/1,1%/VTO ..`, `Bonte 2021/DLK/..`) devuelven `None`: sin regla confirmada.
- Sin ticker confirmado (devuelven `None`): BONTE BADLAR de decreto, BONAR DUAL 2036, `LETRA/U$S/BCRA`, `LETRA/U$S/VARIOS` y los nombres ambiguos "BONO RA … step-up".
- La "P" final de `TY27P`/`TY30P` no sigue regla visible: por eso la tabla `EXCEPCIONES`.
- Si aparece un instrumento nuevo sin ticker, `circulacion_por_ticker` usa como clave el **nombre canónico** (`clave_nombre`: sin `( R )`, `***`, espacios de más ni diferencias de formato en la fecha) y el ticker queda vacío: agregar la regla y un test.
- Las **bajas de canjes** se descuentan por clave (ticker o nombre canónico). Si la clave de la baja no coincide con ninguna del alta, no se crea una fila con circulación negativa: queda en `resultado.attrs["bajas_sin_alta"]` (o `tesoro.bajas_sin_alta()`), con el nombre tal cual figura en el Excel. Es la herramienta para detectar el mismo instrumento escrito distinto en alta y baja.
- Un ticker que junta vencimientos separados por más de 7 días (ej. `TX24` para dos BONCER con cupón del mismo año) se anula con un `UserWarning` y cada bono queda con su nombre como clave, en vez de sumar bonos distintos.

## 3. Estructura real de los Excel (verificada en 2020–2026)

- Índice: `https://www.argentina.gob.ar/economia/finanzas/deudapublica/colocacionesdedeuda`. **Un Excel por año, el de fecha más reciente**
  (la página lista varios cortes del mismo año; sumarlos triplicaría el año). Se elige con `ultimo_por_anio` a partir de la fecha del nombre
  (`colocaciones_30-09-26.xlsx`, `..._31-12-2025_0.xlsx`, `coloc_31_12_2020_.xlsx`; guiones o guiones bajos, año de 2 o 4 dígitos).
- Hojas (2021–2026): `Bonos`, `Letras`, `Letras ISP`, `Canjes- Conversiones` (o `Canjes - Conversiones`), `Otras Operaciones`. Se reconocen
  por nombre **normalizado** (solo letras, minúsculas). El Excel **2020** usa `Colocaciones`, `Otras Colocaciones`, `CANJE`, nombres largos
  de instrumento y una columna `Legislación` (ARG/EXT).
- El **encabezado no está en una fila fija**: es la fila cuya primera celda es `Nombre del Instrumento` (2020: `Instrumento`).
- Columnas por **texto normalizado** (minúsculas, sin acentos, **espacios colapsados**): ojo, el Excel trae `Instrumento  a dar de baja`
  con **doble espacio**. Cambian `(*)`, `(**)`, `Cupón` vs `Cupón/Ajuste de capital` de un año a otro.
- La hoja de canjes tiene **dos bloques**: "Canje" (casi siempre vacío) y "Conversiones" (`Valor Nominal a entregar nuevos`,
  `Instrumento a dar de baja`, `Valor a dar de baja(***)`).
- Se saltean las filas "Total", las notas al pie (`(*) … s/norma`, contienen `/`) y las filas sin VN numérico.
- Fechas como serial de Excel (`origin="1899-12-30"`).

## 4. Noticias (control y posterior al corte)

- Resultado de licitación: 5 `<table>` dentro de `<article>`; la 0 es el resumen. Ticker entre paréntesis (`(S29E7 - reapertura)`, guion `-` o `–`);
  columna `VNO Total en Circulación (*)` (control) y `VNO Adjudicado (*)`. Parser: `parsear_resultado`. Montos en millones, formato argentino (`a_numero`).
- **Conversión** (ej. 20/10, LELINK D30O6): **sí trae tickers** (corrige una versión anterior de esta guía). Una tabla con los tickers nuevos,
  `VNO Adjudicado (*)`, `VNO a ser rescatado de la LELINK D30O6 (*)` y una fila `VNO RESCATADO TOTAL D30O6`. Parser: `parsear_conversion`.
- Se piden las noticias desde 10 días antes del corte y se filtran los títulos que empiezan con "Resultado".
- Los **canjes posteriores al corte que no tengan noticia de conversión** no se incorporan hasta el próximo Excel.

## 5. API

```python
circulacion_por_ticker(ticker=None, anios=None, fecha=None) -> pd.DataFrame   # fecha: circulación a esa fecha (por defecto, todo lo conocido)
    # ticker, instrumento, vencimiento, estado, moneda_origen, emitido_mm, otras_mm, bajas_mm, posterior_mm,
    # circulacion_calculada_mm, amortiza_al_vencimiento, corte_excel, circulacion_informada_mm, fecha_informada
    # (circulacion_calculada_mm = lo que calcula la librería; circulacion_informada_mm = lo que publicó el Ministerio en su última noticia, fecha_informada: sirve de control). ValueError si el ticker no figura en los Excel.
colocaciones(anios=None) -> pd.DataFrame      # una fila por operación; .attrs["corte"] = fecha del último Excel
    # estado = "Vigente" / "Vencido" (vencimiento vs. hoy). Un instrumento Vencido conserva en circulacion_calculada_mm lo que había AL VENCIMIENTO (no se lleva a cero).
movimientos(anios=None) -> pd.DataFrame       # libro: fecha_liquidacion, clave, ticker, concepto, delta_mm, fuente, url (Excel + noticias posteriores al corte)
circulacion_excel(col, fecha=None) -> pd.DataFrame   # emitido/otras/bajas por instrumento al corte (o a `fecha`), suma de movimientos_excel (base de total_emitido); .attrs["bajas_sin_alta"] = bajas que no encuentran su instrumento
bajas_sin_alta(anios=None) -> pd.DataFrame    # diagnóstico: clave, baja_instrumento, baja_ticker, bajas_mm, operaciones
estado_vencimiento(vencimiento, hoy=None)     # 'Vigente' | 'Vencido' | None
historial_licitaciones(desde=None, paginas=10) -> pd.DataFrame   # VNO ofertado/adjudicado, precio de corte, TIREA, circulación (incluye noticias mixtas)
eventos_noticias(desde=None, paginas=10) -> (licitaciones, conversiones)   # cada noticia 'Resultado ...' pasa por los dos parsers
```
Pendientes: `total_emitido()` (envoltorio público de `circulacion_excel`) y `stock_por_tipo()` (§7).

## 6. Validación con datos reales (2026-10-22)

13 tickers contrastados con la columna de circulación de las noticias: 8 exactos con el Excel solo; 3 exactos sumando lo adjudicado
tras el corte (S29E7, TMG28, TXMD9); y los 2 desvíos quedaron explicados:
- **TZXY7:** el Excel 2025 lo llama `…/31-05-27` (año de 2 dígitos). 3.154.722 (2025) + 216.305 + 834.572 (2026) = **4.205.599**, igual a la noticia del 28/09.
- **TMF27:** el Excel incluye una colocación del 15-09-2026 posterior a la noticia usada en la comparación (09-11).

## 7. Pendientes / límites conocidos

- Bonares/Globales (amortizan en cuotas): total no exacto; usar `amortiza_al_vencimiento` para filtrar. Los cupones (`cupones.xlsx`) servirían en una versión futura.
- Feriados no considerados en `liquidacion` (solo fines de semana).
- Segundas vueltas: confirmar que sus noticias traen el dato necesario.
- Excel anteriores a 2020 (nombres distintos): no soportados.
- **Boletín mensual, hoja A.1** (`stock_por_tipo`, millones de USD, mensual desde 2019, filas jerárquicas `nivel_1..3`; descartar ratios entre 0 y 1):
  sin implementar ni probar.
- Fuera de alcance: precios de mercado, conversión ARS→USD (usar `bcra.serie("a3500")`).

## 8. Tests (`tests/`)

- `test_tickers.py`: los 78 ejemplos + variantes reales (año de 2 dígitos, "- Paga en pesos", etc.) + ley.
- `test_tesoro.py`: xlsx sintéticos con la estructura real (doble espacio, "Canjes - Conversiones", notas, "Total", layout 2020), HTML de
  resultado y de conversión, `a_numero`, `liquidacion`, `ultimo_por_anio`, `circulacion_excel`, `circulacion_por_ticker` (con `monkeypatch` de
  `get_html`, `get_bytes` y `mecon.noticias`) y `historial_licitaciones`. Fixture real en `tests/fixtures/resultado_licitacion_2026-10-14.html`
  (valores: S29E7=4.976.326 · TMG28=6.449.527 · TXMD9=8.774.083 · TMVE8=USD 4.194).
