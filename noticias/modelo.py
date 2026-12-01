"""Estructuras de datos del repositorio."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime


@dataclass
class Fuente:
    id: str
    nombre: str
    pais: str
    idioma: str
    prioridad: int
    tipo: str
    url: str
    secciones: list[str] = field(default_factory=list)   # afinidad fuerte
    afinidad: list[str] = field(default_factory=list)    # afinidad débil
    oficial: bool = False
    agregador: bool = False          # Google News multi-medio: mostrar el medio real
    horas_ventana: int | None = None  # ventana propia (p. ej. comunicados oficiales)
    url_respaldo: str | None = None   # Google News si el feed principal falla o llega vacío


@dataclass
class Asignacion:
    seccion: str
    subseccion: str
    puntos: int


@dataclass
class Articulo:
    titulo: str
    enlace: str
    resumen: str
    publicado: datetime
    fuente_id: str
    fuente_nombre: str
    idioma: str
    pais: str
    prioridad: int
    oficial: bool = False
    asignaciones: list[Asignacion] = field(default_factory=list)
    radar: list[str] = field(default_factory=list)
    tambien_en: list[dict] = field(default_factory=list)  # misma noticia en otros medios
    relevancia: float = 0.0

    @property
    def id(self) -> str:
        return hashlib.sha1(self.enlace.encode("utf-8")).hexdigest()[:12]

    @property
    def seccion_principal(self) -> str | None:
        return self.asignaciones[0].seccion if self.asignaciones else None

    def a_dict(self) -> dict:
        d = asdict(self)
        d["id"] = self.id
        d["publicado"] = self.publicado.isoformat()
        return d
