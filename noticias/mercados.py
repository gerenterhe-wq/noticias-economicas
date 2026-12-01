"""Panel de mercados: cotizaciones de cierre de fuentes públicas sin clave API.

- Tipos de cambio de referencia del BCE (XML oficial, diario).
- Índices, divisas, materias primas, bonos y cripto: API pública de gráficos de
  Yahoo Finance (variación frente al cierre anterior), con el CSV público de
  Stooq como respaldo para lo que falte y para bonos europeos y japoneses.

Si una fuente falla, el panel simplemente se muestra incompleto: nunca
bloquea la publicación de la edición.
"""

from __future__ import annotations

import csv
import io
import logging
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import quote

import requests

log = logging.getLogger(__name__)

URL_BCE = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
URL_STOOQ = "https://stooq.com/q/l/?s={simbolos}&f=sd2t2ohlc&h&e=csv"
URL_YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{simbolo}?range=5d&interval=1d"
CABECERAS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}

# (nombre visible, grupo, símbolo Yahoo, símbolo Stooq de respaldo)
INSTRUMENTOS = [
    ("S&P 500", "Bolsas", "^GSPC", "^spx"), ("Nasdaq 100", "Bolsas", "^NDX", "^ndq"),
    ("Dow Jones", "Bolsas", "^DJI", "^dji"), ("DAX", "Bolsas", "^GDAXI", "^dax"),
    ("FTSE 100", "Bolsas", "^FTSE", "^ukx"), ("CAC 40", "Bolsas", "^FCHI", "^cac"),
    ("IBEX 35", "Bolsas", "^IBEX", "^ibex"), ("Euro Stoxx 50", "Bolsas", "^STOXX50E", None),
    ("Nikkei 225", "Bolsas", "^N225", "^nkx"), ("Hang Seng", "Bolsas", "^HSI", "^hsi"),
    ("Shanghai Comp.", "Bolsas", "000001.SS", "^shc"), ("Bovespa", "Bolsas", "^BVSP", "^bvp"),
    ("S&P/BMV IPC", "Bolsas", "^MXX", None), ("Merval", "Bolsas", "^MERV", None),
    ("EUR/USD", "Divisas", "EURUSD=X", "eurusd"), ("USD/JPY", "Divisas", "JPY=X", "usdjpy"),
    ("GBP/USD", "Divisas", "GBPUSD=X", "gbpusd"), ("USD/CNY", "Divisas", "CNY=X", "usdcny"),
    ("USD/MXN", "Divisas", "MXN=X", "usdmxn"), ("USD/BRL", "Divisas", "BRL=X", "usdbrl"),
    ("Índice dólar (DXY)", "Divisas", "DX-Y.NYB", None),
    ("Brent", "Materias primas", "BZ=F", "cb.f"), ("WTI", "Materias primas", "CL=F", "cl.f"),
    ("Gas natural (HH)", "Materias primas", "NG=F", "ng.f"), ("Oro", "Materias primas", "GC=F", "xauusd"),
    ("Plata", "Materias primas", "SI=F", "xagusd"), ("Cobre", "Materias primas", "HG=F", "hg.f"),
    ("Trigo", "Materias primas", "ZW=F", "zw.f"), ("Maíz", "Materias primas", "ZC=F", "zc.f"),
    ("Soja", "Materias primas", "ZS=F", "zs.f"), ("Café", "Materias primas", "KC=F", None),
    ("Cacao", "Materias primas", "CC=F", None),
    ("Bono EE. UU. 10a", "Bonos", "^TNX", "10usy.b"), ("Bono EE. UU. 30a", "Bonos", "^TYX", None),
    ("Bund 10a", "Bonos", None, "10dey.b"), ("Bono España 10a", "Bonos", None, "10esy.b"),
    ("BTP Italia 10a", "Bonos", None, "10ity.b"), ("JGB Japón 10a", "Bonos", None, "10jpy.b"),
    ("Volatilidad VIX", "Riesgo", "^VIX", None),
    ("Bitcoin", "Cripto", "BTC-USD", "btcusd"), ("Ether", "Cripto", "ETH-USD", None),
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


def _yahoo(simbolo: str, timeout: int) -> dict | None:
    """Último cierre y variación frente al cierre anterior (API pública de gráficos)."""
    r = requests.get(URL_YAHOO.format(simbolo=quote(simbolo)), timeout=timeout, headers=CABECERAS)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    cierres = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
    marcas = res.get("timestamp") or []
    if len(cierres) < 2:
        return None
    ultimo = res["meta"].get("regularMarketPrice") or cierres[-1]
    previo = cierres[-2] if abs(ultimo - cierres[-1]) < 1e-9 else cierres[-1]
    fecha = datetime.fromtimestamp(marcas[-1], tz=timezone.utc).date().isoformat() if marcas else ""
    return {"cierre": float(ultimo), "variacion": round((ultimo - previo) / previo * 100, 2) if previo else 0.0,
            "fecha": fecha, "proveedor": "Yahoo Finance"}


def _stooq(simbolos: list[str], timeout: int) -> dict[str, dict]:
    """Respaldo: CSV público de Stooq (variación respecto a la apertura)."""
    if not simbolos:
        return {}
    r = requests.get(URL_STOOQ.format(simbolos=",".join(simbolos)), timeout=timeout, headers=CABECERAS)
    r.raise_for_status()
    datos = {}
    for fila in csv.DictReader(io.StringIO(r.text)):
        try:
            apertura, cierre = float(fila["Open"]), float(fila["Close"])
        except (KeyError, ValueError, TypeError):
            continue  # "N/D"
        datos[(fila.get("Symbol") or "").lower()] = {
            "cierre": cierre, "variacion": round((cierre - apertura) / apertura * 100, 2) if apertura else 0.0,
            "fecha": fila.get("Date", ""), "proveedor": "Stooq"}
    return datos


def cotizaciones(timeout: int = 12) -> list[dict]:
    resultados: dict[str, dict] = {}
    con_yahoo = [i for i in INSTRUMENTOS if i[2]]
    with ThreadPoolExecutor(max_workers=8) as pool:
        futuros = {pool.submit(_yahoo, i[2], timeout): i for i in con_yahoo}
        for f in as_completed(futuros):
            nombre = futuros[f][0]
            try:
                dato = f.result()
                if dato:
                    resultados[nombre] = dato
            except Exception as exc:
                log.info("Yahoo %s: %s", futuros[f][2], exc)
    pendientes = [i for i in INSTRUMENTOS if i[0] not in resultados and i[3]]
    if pendientes:
        try:
            stq = _stooq([i[3] for i in pendientes], timeout)
            for i in pendientes:
                if i[3].lower() in stq:
                    resultados[i[0]] = stq[i[3].lower()]
        except Exception as exc:
            log.warning("Stooq no disponible: %s", exc)
    filas = []
    for nombre, grupo, *_ in INSTRUMENTOS:
        if nombre in resultados:
            filas.append({"nombre": nombre, "grupo": grupo, **resultados[nombre]})
    if not filas:
        raise RuntimeError("ningún proveedor de cotizaciones respondió")
    return filas


def panel(offline: bool = False) -> dict:
    datos: dict = {"cotizaciones": [], "bce": {}, "avisos": []}
    if offline:
        datos["avisos"].append("Modo sin conexión: panel de mercados no disponible.")
        return datos
    for clave, funcion in (("cotizaciones", cotizaciones), ("bce", tipos_bce)):
        try:
            datos[clave] = funcion()
        except Exception as exc:
            log.warning("Panel de mercados (%s) no disponible: %s", clave, exc)
            datos["avisos"].append(f"{clave}: no disponible ({type(exc).__name__})")
    return datos
