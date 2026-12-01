"""Carga y validación de la configuración YAML."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote_plus

import yaml

from .modelo import Fuente

RAIZ = Path(__file__).resolve().parent.parent
DIR_CONFIG = RAIZ / "config"


def _leer(nombre: str, directorio: Path | None = None) -> dict:
    ruta = (directorio or DIR_CONFIG) / nombre
    with open(ruta, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def cargar_taxonomia(directorio: Path | None = None) -> dict:
    datos = _leer("secciones.yaml", directorio)
    ids = [s["id"] for s in datos["secciones"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Hay identificadores de sección duplicados en secciones.yaml")
    bloques = {b["id"] for b in datos["bloques"]}
    for s in datos["secciones"]:
        if s["bloque"] not in bloques:
            raise ValueError(f"La sección {s['id']} usa un bloque desconocido: {s['bloque']}")
    return datos


def cargar_radar(directorio: Path | None = None) -> list[dict]:
    try:
        return _leer("radar.yaml", directorio).get("temas", [])
    except FileNotFoundError:
        return []


def url_google_news(consulta: str, hl: str, gl: str, ceid: str) -> str:
    return (
        "https://news.google.com/rss/search?q="
        f"{quote_plus(consulta)}&hl={hl}&gl={gl}&ceid={ceid}"
    )


def cargar_fuentes(directorio: Path | None = None, secciones_validas: set[str] | None = None):
    datos = _leer("fuentes.yaml", directorio)
    parametros = datos.get("parametros", {})
    gn = parametros.get("google_news", {})
    fuentes: list[Fuente] = []
    for f in datos["fuentes"]:
        if f["tipo"] == "google_news":
            url = url_google_news(
                f["consulta"],
                f.get("hl", gn.get("idioma_hl", "en-US")),
                f.get("gl", gn.get("pais_gl", "US")),
                f.get("ceid", gn.get("ceid", "US:en")),
            )
        else:
            url = f["url"]
        respaldo = None
        if f.get("respaldo_google_news"):
            respaldo = url_google_news(
                f["respaldo_google_news"],
                f.get("hl", gn.get("idioma_hl", "en-US")),
                f.get("gl", gn.get("pais_gl", "US")),
                f.get("ceid", gn.get("ceid", "US:en")),
            )
        fuente = Fuente(
            id=f["id"], nombre=f["nombre"], pais=f.get("pais", ""), idioma=f.get("idioma", "en"),
            prioridad=int(f.get("prioridad", 2)), tipo=f["tipo"], url=url,
            secciones=f.get("secciones", []), afinidad=f.get("afinidad", []),
            oficial=bool(f.get("oficial", False)),
            agregador=bool(f.get("agregador", False)),
            horas_ventana=f.get("horas_ventana"),
            url_respaldo=respaldo,
        )
        if secciones_validas:
            for s in fuente.secciones + fuente.afinidad:
                if s not in secciones_validas:
                    raise ValueError(f"La fuente {fuente.id} referencia una sección inexistente: {s}")
        fuentes.append(fuente)
    return fuentes, parametros
