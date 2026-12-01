"""Agrupa la misma noticia publicada por varios medios y calcula relevancia.

Dos titulares se consideran la misma noticia si comparten al menos el 50 %
de sus palabras significativas (índice de Jaccard). El número de medios que
cubren una noticia es la señal principal para la portada "Lo más destacado".
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from .modelo import Articulo
from .texto import tokens

SIMILITUD_MINIMA = 0.5
MIN_TOKENS = 4


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _preferencia(art: Articulo):
    # Menor es mejor: prioridad de la fuente, que tenga resumen, más reciente.
    return (art.prioridad, 0 if art.resumen else 1, -art.publicado.timestamp())


def deduplicar(articulos: list[Articulo]) -> list[Articulo]:
    # 1) Enlaces idénticos
    por_enlace: dict[str, Articulo] = {}
    for a in articulos:
        previo = por_enlace.get(a.enlace)
        if previo is None or _preferencia(a) < _preferencia(previo):
            por_enlace[a.enlace] = a
    lista = sorted(por_enlace.values(), key=_preferencia)

    # 2) Titulares casi idénticos (índice invertido para no comparar todo con todo)
    toks = [tokens(a.titulo) for a in lista]
    indice: dict[str, list[int]] = defaultdict(list)
    representante: list[int] = list(range(len(lista)))
    resultado: list[int] = []
    for i, ti in enumerate(toks):
        destino = None
        if len(ti) >= MIN_TOKENS:
            candidatos = {j for t in ti for j in indice.get(t, [])}
            mejor = 0.0
            for j in candidatos:
                s = _jaccard(ti, toks[j])
                if s >= SIMILITUD_MINIMA and s > mejor:
                    destino, mejor = j, s
        if destino is None:
            resultado.append(i)
            for t in ti:
                indice[t].append(i)
        else:
            representante[i] = destino
            rep = lista[destino]
            if lista[i].fuente_nombre != rep.fuente_nombre and \
               all(x["fuente"] != lista[i].fuente_nombre for x in rep.tambien_en):
                rep.tambien_en.append({"fuente": lista[i].fuente_nombre, "enlace": lista[i].enlace})
            # heredar etiquetas del duplicado
            for r in lista[i].radar:
                if r not in rep.radar:
                    rep.radar.append(r)
    return [lista[i] for i in resultado]


def puntuar_relevancia(articulos: list[Articulo], ahora: datetime, horas: int) -> None:
    for a in articulos:
        edad = max(0.0, (ahora - a.publicado).total_seconds() / 3600)
        frescura = max(0.0, 1 - edad / max(horas, 1))
        a.relevancia = round(
            2.5 * len(a.tambien_en)          # cobertura cruzada entre medios
            + (4 - a.prioridad)              # peso editorial de la fuente
            + 2.0 * frescura                 # noticias más recientes primero
            + (1.0 if a.oficial else 0.0)    # comunicados oficiales
            + (0.5 if a.resumen else 0.0)
            + 0.3 * (a.asignaciones[0].puntos if a.asignaciones else 0),
            2,
        )
