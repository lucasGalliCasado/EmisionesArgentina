# 01 · BCRA — Estadísticas Monetarias v4.0

**Módulo:** `mercado_ar/bcra.py` · API oficial, pública, sin clave. Requiere `_util.py` de `00`.

## 1. Datos

| Nombre            | idVariable | Qué es                                            | Unidad       |
|-------------------|-----------:|---------------------------------------------------|--------------|
| `a3500`           | 5          | Tipo de cambio mayorista de referencia            | ARS por USD  |
| `tamar_tna`       | 44         | TAMAR bancos privados, nominal anual              | % TNA        |
| `tamar_tea`       | 45         | TAMAR bancos privados, efectivo anual             | % TEA        |
| `repos_1d_monto`  | 151        | Pases entre terceros a 1 día (monto)              | millones ARS |
| `repos_1d_tasa`   | 150        | Pases entre terceros a 1 día (tasa)               | % TNA        |
| `reservas`        | 1          | Reservas internacionales                          | millones USD |
| `compras_divisas` | 78         | Variación de reservas por compra de divisas       | millones USD |

Aclaraciones para el docstring:
- `compras_divisas` es una **proxy** del MULC: no existe una variable con ese nombre.
- `repos_1d_monto` son pases **entre terceros**, no el stock del BCRA.
- El último dato suele tener 1-2 días de rezago.

## 2. Endpoint (verificado el 2026-10-17)

```
GET https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/{idVariable}?desde=&hasta=&limit=
```
- Datos en `results[0].detalle`: lista de `{fecha, valor}`.
- `fecha` es `YYYY-MM-DD`; `valor` es número.
- Vienen en **orden descendente** (se ordena en `a_serie`).
- `limit` máximo **3000** (más → HTTP 400).
- Id inexistente → HTTP 400.
- No usar v2 ni v3 (deprecadas).
- Para explorar otras variables: `GET .../monetarias` (sin id) lista las 1610 disponibles,
  paginadas de a 1000.

## 3. Código completo

```python
from datetime import date, timedelta
import pandas as pd
from ._util import get_json, a_fecha, a_serie

BASE = "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias"

SERIES = {
    "a3500": 5, "tamar_tna": 44, "tamar_tea": 45,
    "repos_1d_monto": 151, "repos_1d_tasa": 150,
    "reservas": 1, "compras_divisas": 78,
}


def serie(nombre, desde=None, hasta=None):
    """Serie diaria del BCRA. Sin 'desde', trae el último año."""
    hasta = a_fecha(hasta) or date.today()
    desde = a_fecha(desde) or hasta - timedelta(days=365)
    data = get_json(f"{BASE}/{SERIES[nombre]}",
                    {"desde": desde.isoformat(), "hasta": hasta.isoformat(), "limit": 3000})
    filas = data["results"][0]["detalle"]
    if len(filas) >= 3000:
        raise ValueError("El BCRA devuelve hasta 3000 datos por pedido: acortá el rango.")
    return a_serie(pd.DataFrame(filas, columns=["fecha", "valor"]), desde, hasta)
```

Eso es todo el módulo (~15 líneas). Lo que se dejó afuera a propósito: paginación (con el
error de arriba alcanza), validación de IDs y listado de variables. Se agregan cuando los necesites.

## 4. Tests (`tests/test_bcra.py`)

```python
import json
from pathlib import Path
from mercado_ar import bcra

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "bcra_a3500.json").read_text())


def test_serie_ascendente_y_float(monkeypatch):
    monkeypatch.setattr(bcra, "get_json", lambda url, params=None: FIXTURE)
    df = bcra.serie("a3500", desde="2026-10-01", hasta="2026-10-31")
    assert list(df.columns) == ["fecha", "valor"]
    assert df["fecha"].is_monotonic_increasing
    assert df["valor"].dtype == float


def test_sin_datos(monkeypatch):
    vacio = {"results": [{"detalle": []}]}
    monkeypatch.setattr(bcra, "get_json", lambda url, params=None: vacio)
    assert bcra.serie("a3500").empty
```

Otros casos útiles: más de 3000 filas lanza `ValueError`; nombre desconocido lanza `KeyError`.

## 5. Checklist
- [ ] `bcra.py` (diccionario + una función)
- [ ] Fixture guardado en `tests/fixtures/`
- [ ] 2-3 tests en `tests/test_bcra.py`
