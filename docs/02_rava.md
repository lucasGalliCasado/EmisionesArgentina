# 02 · Rava — dólar MEP, dólar CCL y riesgo país

**Módulos:** `mercado_ar/rava.py` y `mercado_ar/derivadas.py` · Endpoint **no oficial** de
rava.com: puede cambiar o cortarse sin aviso. Requiere `_util.py` de `00`.

## 1. Datos

| Nombre        | Símbolo Rava   | Unidad         |
|---------------|----------------|----------------|
| `dolar_mep`   | `DOLAR MEP`    | ARS por USD    |
| `dolar_ccl`   | `DOLAR CCL`    | ARS por USD    |
| `riesgo_pais` | `RIESGO PAIS`  | puntos básicos |

Un valor por fecha (el cierre, campo `precio`), más `apertura`, `maximo` y `minimo` como extras.
No se trae ningún otro símbolo de Rava.

## 2. Endpoint (verificado el 2026-10-17)

```
GET https://mercado.rava.com/api/prices/historico/ind/{SIMBOLO}?dias={N}
```
- El símbolo lleva espacio: se codifica como `%20` (`urllib.parse.quote`).
- Sin cookies ni clave.
- **No hay `desde`/`hasta`.** Solo `dias`, que **cuenta ruedas (registros), no días de calendario**.
- El histórico empieza el 2017-12-29; pedir más no da error.
- Símbolo inexistente → HTTP 200 con `datos: []`.
- Respuesta:
  `{"simbolo": "...", "datos": [{precio, maximo, minimo, apertura, fecha, timestamp}]}`
- `fecha` es `"2026-10-05T00:00:00.000Z"`: es la fecha local con una `Z` de adorno.
  **Tomar `fecha[:10]`** (ya lo hace `a_serie`). No convertirla a hora de Buenos Aires: se corre un día.
- Riesgo país viene en puntos básicos (ej. 648).

## 3. Código completo (`rava.py`)

```python
from datetime import date, timedelta
from urllib.parse import quote
import pandas as pd
from ._util import get_json, a_fecha, a_serie

BASE = "https://mercado.rava.com/api/prices/historico/ind"

SIMBOLOS = {"dolar_mep": "DOLAR MEP", "dolar_ccl": "DOLAR CCL", "riesgo_pais": "RIESGO PAIS"}


def serie(nombre, desde=None, hasta=None):
    """Serie diaria de Rava (no oficial). Sin 'desde', trae el último año."""
    hasta = a_fecha(hasta) or date.today()
    desde = a_fecha(desde) or hasta - timedelta(days=365)
    dias = (date.today() - desde).days + 5     # Rava cuenta ruedas: pedimos de más y recortamos
    datos = get_json(f"{BASE}/{quote(SIMBOLOS[nombre])}", {"dias": dias})["datos"]
    df = pd.DataFrame(datos, columns=["fecha", "precio", "apertura", "maximo", "minimo"])
    return a_serie(df.rename(columns={"precio": "valor"}), desde, hasta)
```

Patrón "pedir de más y recortar": como el endpoint no acepta rango, se piden más ruedas de las
necesarias y `a_serie` filtra el rango exacto.

## 4. Derivadas (`derivadas.py`)

Una sola función. Cruza dos series por fecha (solo fechas que están en ambas, sin rellenar):

```python
import pandas as pd


def brecha(num, den):
    """(num / den - 1) * 100, alineando por fecha. Ej.: brecha(mep, a3500)."""
    m = num[["fecha", "valor"]].merge(den[["fecha", "valor"]], on="fecha", suffixes=("_n", "_d"))
    m = m[m["valor_d"] != 0]                    # evita dividir por cero
    return pd.DataFrame({"fecha": m["fecha"],
                         "valor": (m["valor_n"] / m["valor_d"] - 1) * 100}).reset_index(drop=True)
```

Las tres derivadas del proyecto son la misma cuenta con distintos argumentos:
- brecha MEP: `brecha(mep, a3500)`
- brecha CCL: `brecha(ccl, a3500)`
- canje: `brecha(ccl, mep)`

## 5. Tests

`tests/test_rava.py` (con fixture en `tests/fixtures/rava_mep.json`):
```python
def test_fecha_no_se_corre(monkeypatch):
    datos = {"datos": [{"precio": 1500, "maximo": 1, "minimo": 1, "apertura": 1,
                        "fecha": "2026-10-05T00:00:00.000Z", "timestamp": 0}]}
    monkeypatch.setattr(rava, "get_json", lambda url, params=None: datos)
    df = rava.serie("dolar_mep", desde="2026-10-01", hasta="2026-10-31")
    assert df["fecha"].iloc[0].strftime("%Y-%m-%d") == "2026-10-05"
```
Otros: `datos: []` devuelve vacío; fechas repetidas dejan la última; el rango se recorta.

`tests/test_derivadas.py`:
```python
def test_brecha():
    mep = pd.DataFrame({"fecha": pd.to_datetime(["2026-10-01"]), "valor": [1500.0]})
    a3500 = pd.DataFrame({"fecha": pd.to_datetime(["2026-10-01"]), "valor": [1000.0]})
    assert derivadas.brecha(mep, a3500)["valor"].iloc[0] == 50.0
```
Agregar: fechas que no coinciden no aparecen; denominador 0 no rompe.

## 6. Checklist
- [ ] `rava.py` y `derivadas.py`
- [ ] README con el aviso "fuente no oficial"
- [ ] Tests en `tests/`
