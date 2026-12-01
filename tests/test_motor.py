"""Pruebas del motor: python -m pytest -q"""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from noticias.clasificador import Clasificador
from noticias.config import cargar_fuentes, cargar_radar, cargar_taxonomia
from noticias.deduplicador import deduplicar
from noticias.modelo import Articulo
from noticias.texto import compilar_terminos, normalizar

AHORA = datetime(2026, 12, 1, 8, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def clasificador():
    tax = cargar_taxonomia()
    fuentes, _ = cargar_fuentes(secciones_validas={s["id"] for s in tax["secciones"]})
    return Clasificador(tax, fuentes, cargar_radar())


def art(titulo, resumen="", fuente="reuters", prioridad=1, enlace=None):
    return Articulo(titulo=titulo, enlace=enlace or f"https://example.com/{abs(hash(titulo))}",
                    resumen=resumen, publicado=AHORA, fuente_id=fuente, fuente_nombre=fuente,
                    idioma="en", pais="", prioridad=prioridad)


def secciones(a):
    return {x.seccion: x.subseccion for x in a.asignaciones}


def test_normalizar_quita_tildes():
    assert normalizar("Inflación ÁREA") == "inflacion area"


def test_palabra_completa_y_prefijo():
    (_, oro), = compilar_terminos(["oro"])
    assert oro.search("precio del oro") and not oro.search("tesoro publico")
    (_, aranc), = compilar_terminos(["arancel*"])
    assert aranc.search("nuevos aranceles")


def test_taxonomia_y_fuentes_validas():
    tax = cargar_taxonomia()
    assert len(tax["secciones"]) >= 12
    ids = {s["id"] for s in tax["secciones"]}
    for obligatoria in ["internacional", "europa", "america", "asia-pacifico", "medio-oriente",
                        "tecnologicas", "agroalimentarias", "industrias-tradicionales", "riesgo-pais",
                        "mercados-monetarios", "mercados-financieros", "bolsas"]:
        assert obligatoria in ids
    fuentes, _ = cargar_fuentes(secciones_validas=ids)
    assert len({f.id for f in fuentes}) == len(fuentes)


@pytest.mark.parametrize("titulo, esperado", [
    ("ECB raises interest rates as eurozone inflation climbs", {"europa": "zona-euro", "mercados-monetarios": "bancos-centrales"}),
    ("TSMC and Nvidia expand chip production in Arizona", {"tecnologicas": "semiconductores"}),
    ("Fitch downgrades Colombia sovereign rating", {"riesgo-pais": "calificaciones"}),
    ("Soybean and wheat prices climb on drought", {"agroalimentarias": "granos"}),
    ("El Ibex 35 sube impulsado por la banca", {"bolsas": "bolsas-europeas"}),
    ("Saudi Aramco raises oil prices for Asian buyers", {"medio-oriente": "golfo", "energia": "petroleo"}),
    ("ArcelorMittal cuts steel output in Europe", {"industrias-tradicionales": "siderurgia"}),
])
def test_clasificacion(clasificador, titulo, esperado):
    resultado = secciones(clasificador.clasificar(art(titulo)))
    for sec, sub in esperado.items():
        assert resultado.get(sec) == sub, (titulo, resultado)


def test_afinidad_fuerte_de_fuente(clasificador):
    a = clasificador.clasificar(art("Startup unveils new product", fuente="techcrunch"))
    assert a.seccion_principal == "tecnologicas"


def test_sin_coincidencias_va_a_internacional(clasificador):
    a = clasificador.clasificar(art("Lorem ipsum dolor sit amet", fuente="desconocida"))
    assert a.seccion_principal == "internacional"


def test_radar(clasificador):
    a = clasificador.clasificar(art("Brent crude rises as OPEC meets"))
    assert "petroleo" in a.radar


def test_deduplicacion_agrupa_y_conserva_prioritaria():
    a1 = art("ECB signals pause in rate cuts as eurozone inflation edges up", fuente="ft", prioridad=1)
    a2 = art("ECB signals pause in rate cuts as euro zone inflation edges higher", fuente="yahoo", prioridad=3)
    a3 = art("Completely different story about copper", fuente="x")
    unicos = deduplicar([a2, a1, a3])
    assert len(unicos) == 2
    rep = next(u for u in unicos if u.fuente_id == "ft")
    assert rep.tambien_en and rep.tambien_en[0]["fuente"] == "yahoo"


def test_edicion_offline_completa(tmp_path):
    from noticias.__main__ import main
    fixtures = Path(__file__).parent / "fixtures"
    import subprocess, sys
    subprocess.run([sys.executable, str(fixtures / "generar_fixtures.py"), "2026-12-01T07:00:00"], check=True)
    assert main(["--offline", str(fixtures), "--fecha", "2026-12-01T08:00:00", "--salida", str(tmp_path)]) == 0
    assert (tmp_path / "index.html").exists()
    assert (tmp_path / "ediciones/2026-12-01/edicion.md").exists()
    assert (tmp_path / "datos/2026/12/2026-12-01.json").exists()
    assert (tmp_path / "archivo.html").exists()


# ───────────── Respaldo de fuentes y panel de mercados (red simulada) ─────────────

RSS_VACIO = b'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title></channel></rss>'
RSS_GN = ('<?xml version="1.0"?><rss version="2.0"><channel><item><title>ECB holds rates steady - Les Echos</title>'
          '<link>https://news.google.com/x</link><pubDate>Tue, 01 Dec 2026 07:00:00 GMT</pubDate>'
          '<source url="https://lesechos.fr">Les Echos</source></item></channel></rss>').encode()


def _fuente(**kw):
    from noticias.modelo import Fuente
    base = dict(id="lesechos", nombre="Les Echos", pais="FR", idioma="fr", prioridad=1, tipo="rss",
                url="https://principal", url_respaldo="https://respaldo")
    base.update(kw)
    return Fuente(**base)


@pytest.mark.parametrize("principal", ["error", "vacio"])
def test_respaldo_google_news(monkeypatch, principal):
    from noticias import recolector

    def falso(url, timeout, intentos=2):
        if url == "https://principal":
            if principal == "error":
                raise RuntimeError("403 Forbidden")
            return RSS_VACIO
        return RSS_GN

    monkeypatch.setattr(recolector, "_descargar", falso)
    arts, estados = recolector.recolectar([_fuente()], {}, AHORA)
    assert estados[0].ok and "Google News" in estados[0].error
    assert arts[0].titulo == "ECB holds rates steady"      # sin el sufijo " - Medio"
    assert arts[0].fuente_nombre == "Les Echos"


def test_sin_respaldo_el_error_se_reporta(monkeypatch):
    from noticias import recolector
    monkeypatch.setattr(recolector, "_descargar", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("503")))
    _, estados = recolector.recolectar([_fuente(url_respaldo=None)], {}, AHORA)
    assert not estados[0].ok and "503" in estados[0].error


def test_ventana_propia_de_fuentes_oficiales():
    from noticias.recolector import parsear
    viejo = b'<rss version="2.0"><channel><item><title>FOMC statement</title><link>https://fed/x</link>' \
            b'<pubDate>Sun, 29 Nov 2026 12:00:00 GMT</pubDate></item></channel></rss>'
    assert parsear(_fuente(), viejo, AHORA, 30, 10) == []
    assert len(parsear(_fuente(), viejo, AHORA, 96, 10)) == 1


class _Resp:
    def __init__(self, json_=None, text="", status=200):
        self._j, self.text, self.status_code = json_, text, status

    def json(self):
        return self._j

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def test_panel_cascada_de_proveedores(monkeypatch):
    """Yahoo bloquea (429) -> CoinGecko para cripto, FRED para el resto, Stooq para bonos europeos."""
    from noticias import mercados
    monkeypatch.setattr(mercados.time, "sleep", lambda s: None)
    llamadas = {"yahoo": 0}

    class Sesion:
        headers = {}

        def get(self, url, **kw):
            if "chart" in url:
                llamadas["yahoo"] += 1
                return _Resp(status=429)
            return _Resp(text="", status=404)

    def get(url, timeout=None, headers=None):
        if "coingecko" in url:
            return _Resp({"bitcoin": {"usd": 100000, "usd_24h_change": -2.345, "last_updated_at": 1764572400}})
        if "fred" in url:
            if "id=SP500&" in url:
                return _Resp(text="observation_date,SP500\n2026-11-27,6800\n2026-11-28,.\n2026-11-30,6868\n")
            return _Resp(text="observation_date,X\n")
        if "treasury" in url:
            return _Resp(text="\ufeffDate,1 Mo,2 Yr,10 Yr,30 Yr\n11/30/2026,4.3,3.9,4.20,4.6\n11/27/2026,4.3,3.8,4.00,4.5\n")
        if "stooq" in url:
            if "10dey" in url:
                return _Resp(text="Date,Open,High,Low,Close\n2026-11-27,2.5,2.6,2.4,2.50\n2026-11-30,2.5,2.6,2.4,2.55\n")
            return _Resp(text="Date,Open,High,Low,Close\n")
        raise AssertionError(url)

    monkeypatch.setattr(mercados.requests, "get", get)
    monkeypatch.setattr(mercados.requests, "Session", Sesion)
    filas = {f["nombre"]: f for f in mercados.cotizaciones()}
    assert llamadas["yahoo"] == 1                                    # no insiste tras el bloqueo
    assert filas["S&P 500"]["proveedor"] == "FRED (Fed de St. Louis)" and filas["S&P 500"]["variacion"] == 1.0
    assert filas["Bitcoin"]["proveedor"] == "CoinGecko" and filas["Bitcoin"]["variacion"] == -2.35
    assert filas["Bono EE. UU. 10a"]["proveedor"] == "Tesoro de EE. UU."       # antes que FRED
    assert filas["Bono EE. UU. 10a"]["cierre"] == 4.20 and filas["Bono EE. UU. 10a"]["fecha"] == "2026-11-30"
    assert filas["Bund 10a"]["proveedor"] == "Stooq" and filas["Bund 10a"]["variacion"] == 2.0


def test_fred_se_abandona_si_no_responde(monkeypatch):
    from noticias import mercados
    llamadas = []

    def get(url, timeout=None, headers=None):
        llamadas.append(url)
        raise mercados.requests.Timeout("lento")

    monkeypatch.setattr(mercados.requests, "get", get)
    with pytest.raises(mercados.Bloqueado):
        mercados.proveedor_fred({"A": "DGS10", "B": "DGS2", "C": "VIXCLS"}, 12)
    assert len(llamadas) == 1


def test_fred_api_oficial_con_clave(monkeypatch):
    from noticias import mercados
    monkeypatch.setenv("FRED_API_KEY", "clave-de-prueba")
    urls = []

    def get(url, timeout=None, headers=None):
        urls.append(url)
        return _Resp({"observations": [{"date": "2026-11-30", "value": "4.10"},
                                       {"date": "2026-11-28", "value": "."},
                                       {"date": "2026-11-27", "value": "4.00"}]})

    monkeypatch.setattr(mercados.requests, "get", get)
    datos = mercados.proveedor_fred({"Bono EE. UU. 10a": "DGS10"}, 12)
    assert "api.stlouisfed.org" in urls[0] and "api_key=clave-de-prueba" in urls[0]
    assert datos["Bono EE. UU. 10a"] == {"cierre": 4.10, "variacion": 2.5, "fecha": "2026-11-30"}
