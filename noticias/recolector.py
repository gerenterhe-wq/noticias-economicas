"""Descarga concurrente de feeds RSS/Atom y conversión a `Articulo`."""

from __future__ import annotations

import calendar
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import requests

from .modelo import Articulo, Fuente
from .texto import limpiar_html, recortar

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; RepositorioNoticiasEconomicas/1.0; +lector RSS)"
_SUFIJO_GN = re.compile(r"\s+-\s+[^-]{2,60}$")  # Google News añade " - Medio" al titular


@dataclass
class EstadoFuente:
    fuente: Fuente
    ok: bool
    articulos: int = 0
    error: str = ""


def _fecha(entrada) -> datetime | None:
    for campo in ("published_parsed", "updated_parsed", "created_parsed"):
        valor = entrada.get(campo)
        if valor:
            return datetime.fromtimestamp(calendar.timegm(valor), tz=timezone.utc)
    return None


def _medio_original(entrada) -> str | None:
    """En Google News el medio real viene en <source>."""
    src = entrada.get("source")
    if isinstance(src, dict):
        return src.get("title")
    return None


def parsear(fuente: Fuente, contenido: bytes, ahora: datetime, horas: int, maximo: int) -> list[Articulo]:
    feed = feedparser.parse(contenido)
    limite = ahora - timedelta(hours=horas)
    articulos: list[Articulo] = []
    for entrada in feed.entries[: maximo * 2]:
        titulo = limpiar_html(entrada.get("title"))
        enlace = entrada.get("link", "").strip()
        if not titulo or not enlace:
            continue
        publicado = _fecha(entrada) or ahora
        if publicado < limite or publicado > ahora + timedelta(hours=2):
            continue
        resumen = limpiar_html(entrada.get("summary") or entrada.get("description"))
        nombre = fuente.nombre
        if fuente.tipo == "google_news":
            medio = _medio_original(entrada)
            titulo = _SUFIJO_GN.sub("", titulo) if medio else titulo
            if medio and fuente.id not in {"reuters", "nikkei-asia", "caixin"}:
                nombre = medio
            # El resumen de Google News repite el titular y el medio: no aporta.
            resumen = ""
        if resumen.lower().startswith(titulo.lower()):
            resumen = resumen[len(titulo):].strip(" -–:")
        articulos.append(Articulo(
            titulo=titulo, enlace=enlace, resumen=recortar(resumen, 300), publicado=publicado,
            fuente_id=fuente.id, fuente_nombre=nombre, idioma=fuente.idioma, pais=fuente.pais,
            prioridad=fuente.prioridad, oficial=fuente.oficial,
        ))
        if len(articulos) >= maximo:
            break
    return articulos


def _descargar(fuente: Fuente, timeout: int) -> bytes:
    r = requests.get(fuente.url, timeout=timeout, headers={"User-Agent": USER_AGENT,
                     "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    r.raise_for_status()
    return r.content


def recolectar(fuentes: list[Fuente], parametros: dict, ahora: datetime,
               dir_offline: Path | None = None) -> tuple[list[Articulo], list[EstadoFuente]]:
    """Descarga todas las fuentes en paralelo. Si `dir_offline` está definido,
    lee `<id>.xml` de ese directorio en lugar de ir a la red (pruebas/demos)."""
    horas = int(parametros.get("horas_ventana", 30))
    maximo = int(parametros.get("max_por_fuente", 40))
    timeout = int(parametros.get("timeout_segundos", 20))
    hilos = int(parametros.get("hilos", 16))

    def tarea(fuente: Fuente):
        if dir_offline:
            ruta = dir_offline / f"{fuente.id}.xml"
            if not ruta.exists():
                return fuente, None, "sin fichero offline"
            contenido = ruta.read_bytes()
        else:
            contenido = _descargar(fuente, timeout)
        return fuente, parsear(fuente, contenido, ahora, horas, maximo), ""

    articulos: list[Articulo] = []
    estados: list[EstadoFuente] = []
    with ThreadPoolExecutor(max_workers=hilos) as pool:
        futuros = {pool.submit(tarea, f): f for f in fuentes}
        for futuro in as_completed(futuros):
            fuente = futuros[futuro]
            try:
                _, lista, aviso = futuro.result()
            except Exception as exc:  # red, HTTP, parseo...
                log.warning("Fuente %s falló: %s", fuente.id, exc)
                estados.append(EstadoFuente(fuente, False, error=str(exc)[:160]))
                continue
            if lista is None:
                estados.append(EstadoFuente(fuente, False, error=aviso))
                continue
            articulos.extend(lista)
            estados.append(EstadoFuente(fuente, True, articulos=len(lista)))
            log.info("Fuente %-22s %3d noticias", fuente.id, len(lista))
    estados.sort(key=lambda e: (not e.ok, e.fuente.prioridad, e.fuente.nombre))
    return articulos, estados
