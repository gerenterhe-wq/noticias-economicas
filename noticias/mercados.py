"""Panel de mercados: cotizaciones de cierre de fuentes públicas sin clave API.

- Tipos de cambio de referencia del BCE (XML oficial, diario).
- Índices, materias primas, bonos y divisas vía CSV público de Stooq.

Si una fuente falla, el panel simplemente se muestra incompleto: nunca
bloquea la publicación de la edición.
"""

from __future__ import annotations

import csv
import io
import logging
import xml.etree.ElementTree as ET

import requests

log = logging.getLogger(__name__)

URL_BCE = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
URL_STOOQ = "https://stooq.com/q/l/?s={simbolos}&f=sd2t2ohlc&h&e=csv"

# (símbolo Stooq, nombre visible, grupo)
INSTRUMENTOS = [
    ("^spx", "S&P 500", "Bolsas"), ("^ndq", "Nasdaq 100", "Bolsas"), ("^dji", "Dow Jones", "Bolsas"),
    ("^dax", "DAX", "Bolsas"), ("^ukx", "FTSE 100", "Bolsas"), ("^cac", "CAC 40", "Bolsas"),
    ("^ibex", "IBEX 35", "Bolsas"), ("^nkx", "Nikkei 225", "Bolsas"), ("^hsi", "Hang Seng", "Bolsas"),
    ("^shc", "Shanghai Comp.", "Bolsas"), ("^bvp", "Bovespa", "Bolsas"),
    ("eurusd", "EUR/USD", "Divisas"), ("usdjpy", "USD/JPY", "Divisas"), ("gbpusd", "GBP/USD", "Divisas"),
    ("usdcny", "USD/CNY", "Divisas"), ("usdmxn", "USD/MXN", "Divisas"), ("usdbrl", "USD/BRL", "Divisas"),
    ("cb.f", "Brent", "Materias primas"), ("cl.f", "WTI", "Materias primas"),
    ("ng.f", "Gas natural (HH)", "Materias primas"), ("xauusd", "Oro", "Materias primas"),
    ("xagusd", "Plata", "Materias primas"), ("hg.f", "Cobre", "Materias primas"),
    ("zw.f", "Trigo", "Materias primas"), ("zc.f", "Maíz", "Materias primas"), ("zs.f", "Soja", "Materias primas"),
    ("10usy.b", "Bono EE. UU. 10a", "Bonos"), ("10dey.b", "Bund 10a", "Bonos"),
    ("10esy.b", "Bono España 10a", "Bonos"), ("10ity.b", "BTP Italia 10a", "Bonos"),
    ("10jpy.b", "JGB Japón 10a", "Bonos"),
    ("btcusd", "Bitcoin", "Cripto"),
]

DIVISAS_BCE = ["USD", "JPY", "GBP", "CHF", "CNY", "MXN", "BRL", "ARS", "CLP", "COP", "INR", "KRW", "TRY", "ZAR", "AUD", "CAD"]


def tipos_bce(timeout: int = 15) -> dict:
    r = requests.get(URL_BCE, timeout=timeout)
    r.raise_for_status()
    raiz = ET.fromstring(r.content)
    ns = {"e": "http://www.ecb.int/vocabulary/2002-08-01/eurofxref"}
    cubo_fecha = raiz.find(".//e:Cube/e:Cube", ns)
    if cubo_fecha is None:
        return {}
    tasas = {c.get("currency"): float(c.get("rate")) for c in cubo_fecha.findall("e:Cube", ns)}
    return {"fecha": cubo_fecha.get("time"),
            "tasas": [{"divisa": d, "tasa": tasas[d]} for d in DIVISAS_BCE if d in tasas]}


def cotizaciones_stooq(timeout: int = 15) -> list[dict]:
    simbolos = ",".join(s for s, _, _ in INSTRUMENTOS)
    r = requests.get(URL_STOOQ.format(simbolos=simbolos), timeout=timeout,
                     headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    nombres = {s.lower(): (n, g) for s, n, g in INSTRUMENTOS}
    filas = []
    for fila in csv.DictReader(io.StringIO(r.text)):
        simbolo = (fila.get("Symbol") or "").lower()
        if simbolo not in nombres:
            continue
        try:
            apertura, cierre = float(fila["Open"]), float(fila["Close"])
        except (KeyError, ValueError):
            continue  # "N/D"
        nombre, grupo = nombres[simbolo]
        variacion = (cierre - apertura) / apertura * 100 if apertura else 0.0
        filas.append({"simbolo": simbolo, "nombre": nombre, "grupo": grupo, "fecha": fila.get("Date"),
                      "cierre": cierre, "variacion_sesion": round(variacion, 2)})
    orden = {s.lower(): i for i, (s, _, _) in enumerate(INSTRUMENTOS)}
    return sorted(filas, key=lambda f: orden[f["simbolo"]])


def panel(offline: bool = False) -> dict:
    datos: dict = {"cotizaciones": [], "bce": {}, "avisos": []}
    if offline:
        datos["avisos"].append("Modo sin conexión: panel de mercados no disponible.")
        return datos
    for clave, funcion in (("cotizaciones", cotizaciones_stooq), ("bce", tipos_bce)):
        try:
            datos[clave] = funcion()
        except Exception as exc:
            log.warning("Panel de mercados (%s) no disponible: %s", clave, exc)
            datos["avisos"].append(f"{clave}: no disponible ({type(exc).__name__})")
    return datos
