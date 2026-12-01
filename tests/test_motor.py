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
