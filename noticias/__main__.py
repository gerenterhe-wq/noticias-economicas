"""Punto de entrada:  python -m noticias [opciones]

Ejemplos:
  python -m noticias                       # edición de hoy en ./docs
  python -m noticias --salida public       # otro directorio
  python -m noticias --offline tests/fixtures --sin-mercados   # demo sin red
  python -m noticias --solo reuters,ft     # probar un subconjunto de fuentes
  python -m noticias --diagnostico-mercados   # qué proveedores de cotizaciones responden
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import mercados
from .clasificador import Clasificador
from .config import RAIZ, cargar_fuentes, cargar_radar, cargar_taxonomia
from .deduplicador import deduplicar, puntuar_relevancia
from .publicador import construir_edicion, publicar
from .recolector import recolectar


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="noticias", description="Genera la edición diaria de noticias económicas.")
    p.add_argument("--salida", type=Path, default=RAIZ / "docs", help="directorio de publicación (por defecto ./docs)")
    p.add_argument("--config", type=Path, default=None, help="directorio de configuración alternativo")
    p.add_argument("--offline", type=Path, default=None, help="leer feeds de <dir>/<id_fuente>.xml en vez de la red")
    p.add_argument("--fecha", default=None, help="fecha/hora de referencia ISO (por defecto: ahora, UTC)")
    p.add_argument("--solo", default=None, help="ids de fuentes separados por comas")
    p.add_argument("--sin-mercados", action="store_true", help="no descargar el panel de mercados")
    p.add_argument("--diagnostico-mercados", action="store_true",
                   help="probar qué proveedores de cotizaciones responden y salir")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(message)s")

    if args.diagnostico_mercados:
        print("Diagnóstico de proveedores de mercado")
        for fila in mercados.diagnostico():
            print(f"  {fila['estado']:9s} {fila['proveedor']:24s} {fila['segundos']:5.1f}s  {fila['detalle']}")
        return 0

    ahora = datetime.fromisoformat(args.fecha) if args.fecha else datetime.now(timezone.utc)
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=timezone.utc)

    taxonomia = cargar_taxonomia(args.config)
    ids_secciones = {s["id"] for s in taxonomia["secciones"]}
    fuentes, parametros = cargar_fuentes(args.config, ids_secciones)
    if args.solo:
        elegidas = set(args.solo.split(","))
        fuentes = [f for f in fuentes if f.id in elegidas]
    radar = cargar_radar(args.config)

    print(f"▶ Recolectando {len(fuentes)} fuentes…", file=sys.stderr)
    articulos, estados = recolectar(fuentes, parametros, ahora, args.offline)
    ok = sum(1 for e in estados if e.ok)
    print(f"  {ok}/{len(estados)} fuentes respondieron · {len(articulos)} noticias en ventana", file=sys.stderr)
    if not articulos:
        print("✖ No se obtuvo ninguna noticia; no se publica la edición.", file=sys.stderr)
        return 1

    clasificador = Clasificador(taxonomia, fuentes, radar)
    for a in articulos:
        clasificador.clasificar(a)
    articulos = deduplicar(articulos)
    puntuar_relevancia(articulos, ahora, int(parametros.get("horas_ventana", 30)))
    print(f"  {len(articulos)} noticias únicas tras eliminar duplicados", file=sys.stderr)

    panel = mercados.panel(offline=args.sin_mercados or args.offline is not None)
    edicion = construir_edicion(articulos, taxonomia, radar, estados, panel, ahora,
                                max_por_seccion=int(parametros.get("max_por_seccion", 30)))
    rutas = publicar(edicion, args.salida)
    for tipo, ruta in rutas.items():
        print(f"✔ {tipo:8s} {ruta}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
