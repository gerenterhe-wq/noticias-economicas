"""Clasificación multi-etiqueta de noticias en secciones y subsecciones.

Algoritmo (transparente y auditable, sin modelos opacos):

1. Se normaliza titular y resumen (minúsculas, sin tildes).
2. Para cada sección se buscan sus palabras clave y las de sus subsecciones.
   - término en el titular  -> 3 puntos (máx. 3 términos contados)
   - término solo en resumen -> 1 punto  (máx. 3 términos contados)
3. Se suma la afinidad declarada de la fuente: fuerte +3, débil +2.
4. Entran todas las secciones con >= UMBRAL puntos (máx. MAX_SECCIONES).
5. Dentro de cada sección se elige la subsección con más puntos; si ninguna
   coincide, la noticia va a "general" (Otras noticias de la sección).
6. Si ninguna sección alcanza el umbral, se usa la de mayor puntuación > 0;
   si todo es cero, Internacional > general.
"""

from __future__ import annotations

from dataclasses import dataclass

from .modelo import Articulo, Asignacion, Fuente
from .texto import compilar_terminos, normalizar

UMBRAL = 3
MAX_SECCIONES = 5
PESO_TITULAR = 3
PESO_RESUMEN = 1
TOPE_TERMINOS = 3
AFINIDAD_FUERTE = 3
AFINIDAD_DEBIL = 2
SECCION_POR_DEFECTO = "internacional"


@dataclass
class _Sub:
    id: str
    terminos: list


@dataclass
class _Seccion:
    id: str
    terminos: list           # propios + de todas sus subsecciones
    subs: list[_Sub]


def _coincidencias(terminos, texto: str) -> set[str]:
    return {t for t, patron in terminos if patron.search(texto)}


class Clasificador:
    def __init__(self, taxonomia: dict, fuentes: list[Fuente], radar: list[dict] | None = None):
        self.secciones: list[_Seccion] = []
        for s in taxonomia["secciones"]:
            subs = [_Sub(sub["id"], compilar_terminos(sub.get("palabras_clave", [])))
                    for sub in s.get("subsecciones", [])]
            todos = list(s.get("palabras_clave", []))
            for sub in s.get("subsecciones", []):
                todos += sub.get("palabras_clave", [])
            # quitar duplicados preservando orden
            vistos, unicos = set(), []
            for t in todos:
                if t not in vistos:
                    vistos.add(t)
                    unicos.append(t)
            self.secciones.append(_Seccion(s["id"], compilar_terminos(unicos), subs))
        self.fuentes = {f.id: f for f in fuentes}
        self.radar = [(r["id"], compilar_terminos(r.get("palabras_clave", []))) for r in (radar or [])]

    def _puntuar(self, terminos, titulo: str, resumen: str) -> int:
        en_titulo = _coincidencias(terminos, titulo)
        en_resumen = _coincidencias(terminos, resumen) - en_titulo
        return (PESO_TITULAR * min(len(en_titulo), TOPE_TERMINOS)
                + PESO_RESUMEN * min(len(en_resumen), TOPE_TERMINOS))

    def clasificar(self, art: Articulo) -> Articulo:
        titulo = normalizar(art.titulo)
        resumen = normalizar(art.resumen)
        fuente = self.fuentes.get(art.fuente_id)
        fuertes = set(fuente.secciones) if fuente else set()
        debiles = set(fuente.afinidad) if fuente else set()

        candidatas: list[Asignacion] = []
        for sec in self.secciones:
            puntos = self._puntuar(sec.terminos, titulo, resumen)
            if sec.id in fuertes:
                puntos += AFINIDAD_FUERTE
            elif sec.id in debiles:
                puntos += AFINIDAD_DEBIL
            if puntos <= 0:
                continue
            mejor_sub, mejor_pts = "general", 0
            for sub in sec.subs:
                p = self._puntuar(sub.terminos, titulo, resumen)
                if p > mejor_pts:
                    mejor_sub, mejor_pts = sub.id, p
            candidatas.append(Asignacion(sec.id, mejor_sub, puntos))

        candidatas.sort(key=lambda a: a.puntos, reverse=True)
        elegidas = [a for a in candidatas if a.puntos >= UMBRAL][:MAX_SECCIONES]
        if not elegidas:
            elegidas = candidatas[:1] or [Asignacion(SECCION_POR_DEFECTO, "general", 0)]
        art.asignaciones = elegidas

        texto = f"{titulo} {resumen}"
        art.radar = [rid for rid, terminos in self.radar if _coincidencias(terminos, texto)]
        return art
