# 06 · Catálogo de datos de la librería

Todo lo que trae la librería, por fuente. Todas las series devuelven un DataFrame con `fecha` y `valor`
(salvo que se indique otra forma). Estado: ✅ verificado contra la fuente el 2026-10-21, ⚠️ con pendientes.

## BCRA · `bcra.serie(nombre, desde, hasta)` · API oficial · diaria · guía `01`
| Nombre | idVariable | Qué es | Unidad |
|---|---:|---|---|
| `a3500` | 5 | Tipo de cambio mayorista de referencia | ARS por USD |
| `tamar_tna` | 44 | TAMAR bancos privados, nominal anual | % TNA |
| `tamar_tea` | 45 | TAMAR bancos privados, efectivo anual | % TEA |
| `repos_1d_monto` | 151 | Pases entre terceros a 1 día (monto) | millones ARS |
| `repos_1d_tasa` | 150 | Pases entre terceros a 1 día (tasa) | % TNA |
| `reservas` | 1 | Reservas internacionales | millones USD |
| `compras_divisas` | 78 | Variación de reservas por compra de divisas (proxy del MULC) | millones USD |

Variables auxiliares disponibles pero no incluidas: 135, 152, 154, 74, 47.

## Rava · `rava.serie(nombre, desde, hasta)` · no oficial · diaria · guía `02`
| Nombre | Símbolo | Unidad | Columnas extra |
|---|---|---|---|
| `dolar_mep` | DOLAR MEP | ARS por USD | `apertura`, `maximo`, `minimo` |
| `dolar_ccl` | DOLAR CCL | ARS por USD | `apertura`, `maximo`, `minimo` |
| `riesgo_pais` | RIESGO PAIS | puntos básicos | `apertura`, `maximo`, `minimo` |

## A3 y CEM de Matbarofex · `a3.py` · no oficial · guía `03`
| Función | Qué trae | Columnas | Unidad |
|---|---|---|---|
| `volumen_forex(desde, hasta, segmento)` | Volumen operado en Forex por día (`segmento="M"` = MULC) | `fecha`, `valor`, `cant_millones` | ⚠️ a confirmar |
| `bna_spot()` | Último spot del BNA (CEM) | dict: `fecha`, `valor` | ARS por USD |
| `bna_historico(desde, hasta)` | Spot diario del BNA, desde 2020-01-02 | `fecha`, `valor` | ARS por USD (⚠️ qué cotización del BNA) |
| `licitaciones()` | Calendario de próximos eventos de colocación (no trae resultados) | `id`, `titulo`, `inicio`, `fin` | no aplica |

## Ministerio de Economía · noticias · `mecon.py` · scraping HTML · guía `04`
| Función | Qué trae | Columnas |
|---|---|---|
| `noticias(fuente, paginas, desde)` | Noticias de `finanzas` o `economia`, de la más nueva a la más vieja | `fecha` (con zona horaria), `titulo`, `url` |
| `es_licitacion(titulo)` | True si habla de llamado, resultado, conversión, canje o segunda vuelta | bool |

## Tesoro · montos en circulación · `tesoro.py` + `tickers.py` · guía `05`
| Función | Fuente | Qué trae | Estado |
|---|---|---|---|
| `circulacion_por_ticker(ticker=None)` | Excel de colocaciones (en memoria) + noticias | VN **total** en circulación (emitido + otras − bajas + posterior al corte), con control contra la noticia; columna `estado` (Vigente/Vencido: en los vencidos el monto es el que había al vencimiento); `.attrs["bajas_sin_alta"]` con las bajas que no encontraron su instrumento | ✅ validado 2026-10-22; exacto solo para bullet (`amortiza_al_vencimiento`) |
| `historial_licitaciones()` | Noticias de resultados | VNO ofertado/adjudicado, VE, precio de corte, TIREA, circulación, por ticker y licitación | ✅ |
| `colocaciones(anios)` | Excel de colocaciones | Cada operación (Bonos, Letras, ISP, Canjes, Otras) | ✅ |
| `circulacion_excel(col)` | Excel | Emitido/otras/bajas por instrumento al corte | ✅ (base de `total_emitido`) |
| `tickers.ticker(nombre, ley)` | — | Nombre del Excel → ticker | ✅ 78 ejemplos + variantes |
| `total_emitido(anios)` | Excel | Envoltorio público de `circulacion_excel` | pendiente |
| `stock_por_tipo()` | Boletín mensual, hoja A.1 | Stock de deuda por tipo, mensual desde 2019, millones USD | pendiente |

## Derivadas · `derivadas.brecha(num, den)` · guía `02`
Cruzan dos series por fecha, en %: `brecha(mep, a3500)`, `brecha(ccl, a3500)`, `brecha(ccl, mep)`,
y opcionalmente `brecha(bna, a3500)`.

## Fuera de la librería
IOL (se quitó), API oficial de A3 con key, renta fija de A3, precios de mercado de bonos.
