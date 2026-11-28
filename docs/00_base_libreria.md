# 00 · Base de la librería (versión mínima)

Principios, en orden de prioridad:
1. **Lo más liviano y claro posible.** Pocas dependencias, pocos archivos, funciones cortas.
2. **Se construye de cero**, sin arrastrar nada de la API anterior (sin servidor, caché,
   reintentos, jerarquía de errores, catálogos con metadatos).
3. **Los tests viven fuera del paquete**, en `tests/`.

Fuentes: BCRA (`01`), Rava (`02`), A3 + CEM de Matbarofex (`03`), noticias del Ministerio de Economía (`04`) y montos emitidos del Tesoro (`05`).

## 1. Qué hace la librería

Funciones que descargan una serie y devuelven un `pandas.DataFrame` con columnas
`fecha` (datetime) y `valor` (float), ascendente y sin fechas repetidas.

```python
from mercado_ar import bcra, rava, derivadas

a3500 = bcra.serie("a3500", desde="2026-01-01")
mep   = rava.serie("dolar_mep", desde="2026-01-01")
derivadas.brecha(mep, a3500)        # brecha MEP vs A3500, en %
```

## 2. Estructura (plana, sin `src/`)

```
mercado_ar/                 <- carpeta del proyecto
├── pyproject.toml
├── .gitignore
├── mercado_ar/             <- el paquete: solo código de la librería
│   ├── __init__.py
│   ├── _util.py
│   ├── bcra.py
│   ├── rava.py
│   ├── a3.py                <- A3 + BNA del CEM
│   ├── mecon.py             <- noticias del Ministerio
│   ├── tesoro.py            <- montos emitidos y en circulación
│   └── derivadas.py
└── tests/                  <- tests aparte, fuera del paquete
    ├── fixtures/           <- respuestas crudas guardadas (.json)
    ├── test_bcra.py
    ├── test_rava.py
    ├── test_a3.py
    ├── test_mecon.py
    ├── test_tesoro.py
    └── test_derivadas.py
```

Total: 8 archivos de código. Cada fuente es un módulo independiente.

## 3. `pyproject.toml`

```toml
[build-system]
requires = ["setuptools"]
build-backend = "setuptools.build_meta"

[project]
name = "mercado-ar"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = ["requests", "pandas", "beautifulsoup4", "lxml", "openpyxl"]

[tool.setuptools]
packages = ["mercado_ar"]
```

Instalar en modo editable (los cambios se ven al instante) y correr tests:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e . pytest
pytest
```

## 4. `__init__.py`

```python
from . import bcra, rava, a3, mecon, tesoro, derivadas
```

## 5. `_util.py` — lo único compartido

Cinco cosas: pedir JSON, pedir HTML (`get_html`, ver `04`), bajar archivos en memoria (`get_bytes`, sin caché ni disco, ver `05`), convertir fechas, y dejar una serie limpia. Así cada fuente
queda en unas pocas líneas.

```python
from datetime import date, datetime
import pandas as pd
import requests


def get_json(url, params=None):
    r = requests.get(url, params=params, timeout=30, headers={"User-Agent": "mercado-ar"})
    r.raise_for_status()          # si la fuente falla, el error sube tal cual
    return r.json()


def a_fecha(x):
    """Acepta None, 'YYYY-MM-DD', date o datetime y devuelve date (o None)."""
    if x is None or isinstance(x, date) and not isinstance(x, datetime):
        return x
    return x.date() if isinstance(x, datetime) else date.fromisoformat(x)


def a_serie(df, desde, hasta):
    """Deja el DataFrame listo: fechas reales, orden ascendente, sin duplicados, en rango."""
    if df.empty:
        return pd.DataFrame({"fecha": pd.to_datetime([]), "valor": []})
    df = df.assign(fecha=pd.to_datetime(df["fecha"].str[:10]),   # '2026-10-05T00:00...' -> '2026-10-05'
                   valor=df["valor"].astype(float))
    df = df.drop_duplicates("fecha", keep="last").sort_values("fecha")
    return df[(df["fecha"].dt.date >= desde) & (df["fecha"].dt.date <= hasta)].reset_index(drop=True)
```

## 6. Reglas simples (valen para todas las fuentes)

- Un módulo = una fuente. Si una fuente cambia, tocas solo ese archivo.
- Sin manejo de errores propio: si la fuente falla o el nombre de serie no existe, sube el
  error normal de Python (`HTTPError`, `KeyError`). Es suficiente para empezar.
- Sin rellenar fines de semana ni feriados.
- Credenciales: ninguna de estas fuentes las necesita en la v0.1.
- `.gitignore` con `.venv`, `__pycache__`, `.env`.

## 7. Cómo se testea (fuera del paquete)

- Guarda una respuesta real de cada fuente en `tests/fixtures/`.
- En el test, reemplaza `get_json` del módulo por una función que devuelve el fixture;
  así no hay red. Funciona porque el módulo hizo `from ._util import get_json`, y
  `monkeypatch` reemplaza ese nombre dentro del módulo.
- Un test chico por comportamiento: parseo, orden, duplicados, rango, vacío.

## 8. Orden para construir
1. `_util.py` y `bcra.py` (la más simple). 2. `rava.py` y `derivadas.py`. 3. `a3.py`. 4. `mecon.py`. 5. `tesoro.py` (depende de `mecon.py`).
