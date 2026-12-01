"""Descarga concurrente de feeds RSS/Atom y conversión a `Articulo`."""

from __future__ import annotations

import calendar
import logging
import re
import time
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


def parsear(fuente: Fuente, contenido: bytes, ahora: datetime, horas: int, maximo: int,
            es_google_news: bool | None = None) -> list[Articulo]:
    feed = feedparser.parse(contenido)
    if es_google_news is None:
        es_google_news = fuente.tipo == "google_news"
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
        if es_google_news:
            medio = _medio_original(entrada)
            titulo = _SUFIJO_GN.sub("", titulo) if medio else titulo
            if medio and fuente.agregador:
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


CABECERAS = {"User-Agent": USER_AGENT,
             "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"}
REINTENTABLES = {429, 500, 502, 503, 504}


def _descargar(url: str, timeout: int, intentos: int = 2) -> bytes:
    """GET con un reintento ante errores transitorios (5xx, 429, timeouts)."""
    for intento in range(intentos):
        try:
            r = requests.get(url, timeout=timeout, headers=CABECERAS)
            if r.status_code in REINTENTABLES and intento + 1 < intentos:
                time.sleep(3)
                continue
            r.raise_for_status()
            return r.content
        except (requests.ConnectionError, requests.Timeout):
            if intento + 1 >= intentos:
                raise
            time.sleep(3)
    raise RuntimeError("inalcanzable")


def recolectar(fuentes: list[Fuente], parametros: dict, ahora: datetime,
               dir_offline: Path | None = None) -> tuple[list[Articulo], list[EstadoFuente]]:
    """Descarga todas las fuentes en paralelo. Si `dir_offline` está definido,
    lee `<id>.xml` de ese directorio en lugar de ir a la red (pruebas/demos)."""
    horas = int(parametros.get("horas_ventana", 30))
    maximo = int(parametros.get("max_por_fuente", 40))
    timeout = int(parametros.get("timeout_segundos", 20))
    hilos = int(parametros.get("hilos", 16))

    def tarea(fuente: Fuente):
        h = int(fuente.horas_ventana or horas)
        if dir_offline:
            ruta = dir_offline / f"{fuente.id}.xml"
            if not ruta.exists():
                return fuente, None, "sin fichero offline"
            return fuente, parsear(fuente, ruta.read_bytes(), ahora, h, maximo), ""
        error_principal = None
        try:
            lista = parsear(fuente, _descargar(fuente.url, timeout), ahora, h, maximo)
            if lista or not fuente.url_respaldo:
                return fuente, lista, ""
        except Exception as exc:
            if not fuente.url_respaldo:
                raise
            error_principal = exc
        # Feed caído, bloqueado o vacío: se recurre a Google News.
        lista = parsear(fuente, _descargar(fuente.url_respaldo, timeout), ahora, h, maximo,
                        es_google_news=True)
        motivo = f"feed principal {'falló' if error_principal else 'vacío'}; vía Google News"
        log.info("Fuente %s: %s", fuente.id, motivo)
        return fuente, lista, motivo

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
            estados.append(EstadoFuente(fuente, True, articulos=len(lista), error=aviso))
            log.info("Fuente %-22s %3d noticias", fuente.id, len(lista))
    estados.sort(key=lambda e: (not e.ok, e.fuente.prioridad, e.fuente.nombre))
    return articulos, estados
