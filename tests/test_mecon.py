import pytest
from mercado_ar import mecon

HTML = """<html><body>
<a class="panel panel-default" href="/noticias/resultado-a"><div class="panel-body">
<time datetime="2026-10-20 17:15:44">20 de octubre de 2026</time><h3>Resultado de la licitación para la conversión de la LELINK D30O6</h3></div></a>
<a class="panel panel-default" href="/noticias/informe-b"><div class="panel-body">
<time datetime="2026-10-19 10:00:00">19 de octubre de 2026</time><h3>Informe de recaudación</h3></div></a>
<a class="panel" href="/otra/cosa"><time datetime="2026-10-01 00:00:00"></time><h3>No es noticia</h3></a>
</body></html>"""


def test_parsear_filtra_y_extrae():
    items = mecon._parsear(HTML)
    assert [i["url"] for i in items] == ["https://www.argentina.gob.ar/noticias/resultado-a",
                                         "https://www.argentina.gob.ar/noticias/informe-b"]
    assert items[0]["fecha"] == "2026-10-20 17:15:44"


def test_noticias_zona_horaria(monkeypatch):
    monkeypatch.setattr(mecon, "get_html", lambda url, params=None: HTML)
    monkeypatch.setattr(mecon.time, "sleep", lambda s: None)
    df = mecon.noticias(paginas=1)
    assert len(df) == 2 and str(df["fecha"].dt.tz) == "America/Argentina/Buenos_Aires"


def test_pagina_vacia_avisa_y_corta(monkeypatch):
    monkeypatch.setattr(mecon, "get_html", lambda url, params=None: "<html></html>")
    monkeypatch.setattr(mecon.time, "sleep", lambda s: None)
    with pytest.warns(UserWarning):
        assert mecon.noticias(paginas=3).empty


def test_es_licitacion():
    assert mecon.es_licitacion("LLAMADO A LICITACIÓN de instrumentos del Tesoro")
    assert mecon.es_licitacion("Resultado de la licitación de Letras")
    assert not mecon.es_licitacion("Informe de recaudación")
