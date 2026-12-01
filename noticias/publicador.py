"""Construye la edición del día y la publica en JSON, Markdown y HTML."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .modelo import Articulo
from .recolector import EstadoFuente

DIR_PLANTILLAS = Path(__file__).resolve().parent.parent / "plantillas"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
IDIOMAS = {"es": "ES", "en": "EN", "pt": "PT", "fr": "FR", "de": "DE", "it": "IT"}


def fecha_larga(d: datetime) -> str:
    return f"{DIAS[d.weekday()].capitalize()}, {d.day} de {MESES[d.month - 1]} de {d.year}"


def construir_edicion(articulos: list[Articulo], taxonomia: dict, radar_cfg: list[dict],
                      estados: list[EstadoFuente], panel: dict, ahora: datetime,
                      max_por_seccion: int = 30, n_destacados: int = 12) -> dict:
    por_id = {a.id: a for a in articulos}

    # ── Secciones ───────────────────────────────────────────────
    bloques = []
    conteo_secciones: Counter = Counter()
    for bloque in taxonomia["bloques"]:
        secciones = []
        for s in (x for x in taxonomia["secciones"] if x["bloque"] == bloque["id"]):
            asignados = []
            for a in articulos:
                for asg in a.asignaciones:
                    if asg.seccion == s["id"]:
                        asignados.append((a.relevancia + 0.3 * asg.puntos, a, asg.subseccion))
                        break
            asignados.sort(key=lambda x: x[0], reverse=True)
            conteo_secciones[s["id"]] = len(asignados)
            asignados = asignados[:max_por_seccion]
            subs = []
            for sub in s.get("subsecciones", []) + [{"id": "general", "nombre": "Otras noticias"}]:
                lista = [a.id for _, a, sid in asignados if sid == sub["id"]]
                if lista:
                    subs.append({"id": sub["id"], "nombre": sub["nombre"], "articulos": lista})
            secciones.append({
                "id": s["id"], "nombre": s["nombre"], "icono": s.get("icono", ""),
                "descripcion": s.get("descripcion", ""), "total": conteo_secciones[s["id"]],
                "mostradas": len(asignados), "subsecciones": subs,
                "catalogo_subsecciones": [x["nombre"] for x in s.get("subsecciones", [])],
            })
        bloques.append({"id": bloque["id"], "nombre": bloque["nombre"], "secciones": secciones})

    # ── Lo más destacado: cobertura cruzada + relevancia ───────
    destacados = sorted(articulos, key=lambda a: (len(a.tambien_en) > 0, a.relevancia), reverse=True)
    destacados = [a.id for a in destacados[:n_destacados]]

    # ── Mi radar ───────────────────────────────────────────────
    radar = []
    for tema in radar_cfg:
        lista = sorted((a for a in articulos if tema["id"] in a.radar), key=lambda a: a.relevancia, reverse=True)
        if lista:
            radar.append({"id": tema["id"], "nombre": tema["nombre"], "total": len(lista),
                          "articulos": [a.id for a in lista[:8]]})

    # ── Comunicados oficiales ──────────────────────────────────
    oficiales = [a.id for a in sorted((a for a in articulos if a.oficial),
                                       key=lambda a: a.publicado, reverse=True)]

    idiomas = Counter(a.idioma for a in articulos)
    return {
        "fecha": ahora.date().isoformat(),
        "fecha_larga": fecha_larga(ahora),
        "generado": ahora.isoformat(timespec="minutes"),
        "totales": {
            "noticias": len(articulos),
            "fuentes_ok": sum(1 for e in estados if e.ok),
            "fuentes_total": len(estados),
            "medios_distintos": len({a.fuente_nombre for a in articulos}),
            "idiomas": dict(idiomas.most_common()),
            "por_seccion": dict(conteo_secciones),
        },
        "destacados": destacados,
        "radar": radar,
        "oficiales": oficiales,
        "bloques": bloques,
        "panel": panel,
        "fuentes": [{"id": e.fuente.id, "nombre": e.fuente.nombre, "pais": e.fuente.pais,
                     "idioma": e.fuente.idioma, "ok": e.ok, "articulos": e.articulos, "error": e.error}
                    for e in estados],
        "articulos": {k: v.a_dict() for k, v in por_id.items()},
    }


def _entorno() -> Environment:
    env = Environment(loader=FileSystemLoader(DIR_PLANTILLAS),
                      autoescape=select_autoescape(["html", "j2"]), trim_blocks=True, lstrip_blocks=True)
    env.filters["hora"] = lambda iso: iso[11:16] if iso else ""
    env.filters["idioma"] = lambda c: IDIOMAS.get(c, c.upper())
    env.filters["num"] = lambda x, d=2: f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return env


def _leer_indice(ruta: Path) -> list[dict]:
    if ruta.exists():
        return json.loads(ruta.read_text(encoding="utf-8"))
    return []


def publicar(edicion: dict, salida: Path) -> dict[str, Path]:
    """Escribe la edición. Estructura resultante:

    salida/
      index.html                         <- última edición
      archivo.html                       <- hemeroteca
      ediciones/AAAA-MM-DD/index.html    <- edición permanente
      ediciones/AAAA-MM-DD/edicion.md    <- resumen en Markdown
      datos/AAAA/MM/AAAA-MM-DD.json      <- datos estructurados completos
      datos/indice.json                  <- índice de ediciones
    """
    env = _entorno()
    fecha = edicion["fecha"]
    anio, mes, _ = fecha.split("-")
    dir_ed = salida / "ediciones" / fecha
    dir_datos = salida / "datos" / anio / mes
    dir_ed.mkdir(parents=True, exist_ok=True)
    dir_datos.mkdir(parents=True, exist_ok=True)

    ruta_json = dir_datos / f"{fecha}.json"
    ruta_json.write_text(json.dumps(edicion, ensure_ascii=False, indent=1), encoding="utf-8")

    # Índice de ediciones (hemeroteca)
    ruta_indice = salida / "datos" / "indice.json"
    indice = [e for e in _leer_indice(ruta_indice) if e["fecha"] != fecha]
    indice.append({"fecha": fecha, "fecha_larga": edicion["fecha_larga"],
                   "noticias": edicion["totales"]["noticias"],
                   "medios": edicion["totales"]["medios_distintos"],
                   "titular": edicion["articulos"][edicion["destacados"][0]]["titulo"] if edicion["destacados"] else ""})
    indice.sort(key=lambda e: e["fecha"], reverse=True)
    ruta_indice.write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")

    plantilla = env.get_template("edicion.html.j2")
    html_ed = plantilla.render(ed=edicion, raiz="../../", indice=indice[:30])
    (dir_ed / "index.html").write_text(html_ed, encoding="utf-8")

    md = env.get_template("edicion.md.j2").render(ed=edicion)
    (dir_ed / "edicion.md").write_text(md, encoding="utf-8")

    rutas = {"json": ruta_json, "html": dir_ed / "index.html", "md": dir_ed / "edicion.md"}

    # La portada (index.html) siempre es la edición más reciente.
    if indice and indice[0]["fecha"] == fecha:
        (salida / "index.html").write_text(
            plantilla.render(ed=edicion, raiz="", indice=indice[:30]), encoding="utf-8")
        shutil.copyfile(dir_ed / "edicion.md", salida / "ultima-edicion.md")
        rutas["portada"] = salida / "index.html"

    (salida / "archivo.html").write_text(env.get_template("archivo.html.j2").render(indice=indice),
                                          encoding="utf-8")
    return rutas
