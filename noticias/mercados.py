"""Panel de mercados: cotizaciones de fuentes públicas sin clave API.

Proveedores en cascada (cada instrumento usa el primero que responda):

1. Yahoo Finance: API pública de gráficos, con sesión y crumb. Puede
   bloquear (HTTP 429) las IP de centros de datos; si lo hace, se abandona
   enseguida para no insistir.
2. CoinGecko: API pública para bitcoin y ether (variación de 24 h).
3. FRED (Reserva Federal de St. Louis): series oficiales diarias en CSV
   (índices de EE. UU., Nikkei, divisas, crudo, gas, bonos del Tesoro, VIX).
   Muy fiable; los datos pueden ir con un día de retraso.
4. Stooq: CSV por símbolo, como último intento para bonos europeos y japoneses.

Además: tipos de cambio de referencia del BCE (XML oficial, diario).
Si un proveedor falla, el panel se muestra incompleto: nunca bloquea la edición.
"""

from __future__ import annotations

import csv
import io
import logging
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

import requests

log = logging.getLogger(__name__)

URL_BCE = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
URL_YAHOO = "https://query2.finance.yahoo.com/v8/finance/chart/{simbolo}?range=5d&interval=1d"
URL_COINGECKO = ("https://api.coingecko.com/api/v3/simple/price?ids={ids}"
                 "&vs_currencies=usd&include_24hr_change=true&include_last_updated_at=true")
URL_FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={serie}&cosd={desde}"
URL_STOOQ = "https://stooq.com/q/l/?s={simbolo}&f=sd2t2ohlc&h&e=csv"
CABECERAS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/124 Safari/537.36", "Accept": "*/*"}

# nombre visible, grupo, símbolos por proveedor
INSTRUMENTOS = [
    ("S&P 500", "Bolsas", {"yahoo": "^GSPC", "fred": "SP500"}),
    ("Nasdaq 100", "Bolsas", {"yahoo": "^NDX", "fred": "NASDAQ100"}),
    ("Dow Jones", "Bolsas", {"yahoo": "^DJI", "fred": "DJIA"}),
    ("DAX", "Bolsas", {"yahoo": "^GDAXI", "stooq": "^dax"}),
    ("FTSE 100", "Bolsas", {"yahoo": "^FTSE", "stooq": "^ukx"}),
    ("CAC 40", "Bolsas", {"yahoo": "^FCHI", "stooq": "^cac"}),
    ("IBEX 35", "Bolsas", {"yahoo": "^IBEX", "stooq": "^ibex"}),
    ("Euro Stoxx 50", "Bolsas", {"yahoo": "^STOXX50E"}),
    ("Nikkei 225", "Bolsas", {"yahoo": "^N225", "fred": "NIKKEI225"}),
    ("Hang Seng", "Bolsas", {"yahoo": "^HSI", "stooq": "^hsi"}),
    ("Shanghai Comp.", "Bolsas", {"yahoo": "000001.SS", "stooq": "^shc"}),
    ("Bovespa", "Bolsas", {"yahoo": "^BVSP", "stooq": "^bvp"}),
    ("S&P/BMV IPC", "Bolsas", {"yahoo": "^MXX"}),
    ("Merval", "Bolsas", {"yahoo": "^MERV"}),
    ("EUR/USD", "Divisas", {"yahoo": "EURUSD=X", "fred": "DEXUSEU"}),
    ("USD/JPY", "Divisas", {"yahoo": "JPY=X", "fred": "DEXJPUS"}),
    ("GBP/USD", "Divisas", {"yahoo": "GBPUSD=X", "fred": "DEXUSUK"}),
    ("USD/CNY", "Divisas", {"yahoo": "CNY=X", "fred": "DEXCHUS"}),
    ("USD/MXN", "Divisas", {"yahoo": "MXN=X", "fred": "DEXMXUS"}),
    ("USD/BRL", "Divisas", {"yahoo": "BRL=X", "fred": "DEXBZUS"}),
    ("Índice dólar (DXY)", "Divisas", {"yahoo": "DX-Y.NYB"}),
    ("Brent", "Materias primas", {"yahoo": "BZ=F", "fred": "DCOILBRENTEU"}),
    ("WTI", "Materias primas", {"yahoo": "CL=F", "fred": "DCOILWTICO"}),
    ("Gas natural (HH)", "Materias primas", {"yahoo": "NG=F", "fred": "DHHNGSP"}),
    ("Oro", "Materias primas", {"yahoo": "GC=F", "stooq": "xauusd"}),
    ("Plata", "Materias primas", {"yahoo": "SI=F", "stooq": "xagusd"}),
    ("Cobre", "Materias primas", {"yahoo": "HG=F", "stooq": "hg.f"}),
    ("Trigo", "Materias primas", {"yahoo": "ZW=F", "stooq": "zw.f"}),
    ("Maíz", "Materias primas", {"yahoo": "ZC=F", "stooq": "zc.f"}),
    ("Soja", "Materias primas", {"yahoo": "ZS=F", "stooq": "zs.f"}),
    ("Café", "Materias primas", {"yahoo": "KC=F"}),
    ("Cacao", "Materias primas", {"yahoo": "CC=F"}),
    ("Bono EE. UU. 2a", "Bonos", {"fred": "DGS2"}),
    ("Bono EE. UU. 10a", "Bonos", {"yahoo": "^TNX", "fred": "DGS10"}),
    ("Bono EE. UU. 30a", "Bonos", {"yahoo": "^TYX", "fred": "DGS30"}),
    ("Bund 10a", "Bonos", {"stooq": "10dey.b"}),
    ("Bono España 10a", "Bonos", {"stooq": "10esy.b"}),
    ("BTP Italia 10a", "Bonos", {"stooq": "10ity.b"}),
    ("JGB Japón 10a", "Bonos", {"stooq": "10jpy.b"}),
    ("Volatilidad VIX", "Riesgo", {"yahoo": "^VIX", "fred": "VIXCLS"}),
    ("High yield EE. UU. (dif.)", "Riesgo", {"fred": "BAMLH0A0HYM2"}),
    ("Bitcoin", "Cripto", {"coingecko": "bitcoin", "yahoo": "BTC-USD", "fred": "CBBTCUSD"}),
    ("Ether", "Cripto", {"coingecko": "ethereum", "yahoo": "ETH-USD", "fred": "CBETHUSD"}),
]
ORDEN_PROVEEDORES = ["coingecko", "yahoo", "fred", "stooq"]
GRUPOS_EN_PORCENTAJE = {"Bonos"}


class Bloqueado(Exception):
    """El proveedor rechaza las peticiones (p. ej. HTTP 429): no insistir."""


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


def _variacion(ultimo: float, previo: float | None) -> float:
    return round((ultimo - previo) / previo * 100, 2) if previo else 0.0


# ─────────────── Yahoo Finance ───────────────
def _sesion_yahoo(timeout: int) -> tuple[requests.Session, str]:
    s = requests.Session()
    s.headers.update(CABECERAS)
    try:
        s.get("https://fc.yahoo.com", timeout=timeout, allow_redirects=True)  # fija la cookie
    except requests.RequestException:
        pass
    crumb = ""
    try:
        r = s.get("https://query2.finance.yahoo.com/v1/test/getcrumb", timeout=timeout)
        if r.status_code == 200 and len(r.text) < 40:
            crumb = r.text.strip()
    except requests.RequestException:
        pass
    return s, crumb


def _yahoo_uno(sesion: requests.Session, crumb: str, simbolo: str, timeout: int) -> dict | None:
    url = URL_YAHOO.format(simbolo=quote(simbolo)) + (f"&crumb={quote(crumb)}" if crumb else "")
    r = sesion.get(url, timeout=timeout)
    if r.status_code in (401, 403, 429):
        raise Bloqueado(f"HTTP {r.status_code}")
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    cierres = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
    if len(cierres) < 2:
        return None
    ultimo = res["meta"].get("regularMarketPrice") or cierres[-1]
    previo = cierres[-2] if abs(ultimo - cierres[-1]) < 1e-9 else cierres[-1]
    marcas = res.get("timestamp") or []
    fecha = datetime.fromtimestamp(marcas[-1], tz=timezone.utc).date().isoformat() if marcas else ""
    return {"cierre": float(ultimo), "variacion": _variacion(ultimo, previo), "fecha": fecha}


def proveedor_yahoo(simbolos: dict[str, str], timeout: int) -> dict[str, dict]:
    """Secuencial y con pausa; si Yahoo bloquea, se abandona al instante."""
    sesion, crumb = _sesion_yahoo(timeout)
    datos = {}
    for nombre, simbolo in simbolos.items():
        try:
            d = _yahoo_uno(sesion, crumb, simbolo, timeout)
            if d:
                datos[nombre] = d
        except Bloqueado as exc:
            log.warning("Yahoo Finance bloquea las peticiones (%s); se usan otros proveedores", exc)
            break
        except Exception as exc:
            log.info("Yahoo %s: %s", simbolo, exc)
        time.sleep(0.25)
    return datos


# ─────────────── CoinGecko ───────────────
def proveedor_coingecko(simbolos: dict[str, str], timeout: int) -> dict[str, dict]:
    r = requests.get(URL_COINGECKO.format(ids=",".join(simbolos.values())), timeout=timeout, headers=CABECERAS)
    r.raise_for_status()
    js = r.json()
    datos = {}
    for nombre, cid in simbolos.items():
        d = js.get(cid)
        if d and d.get("usd"):
            fecha = datetime.fromtimestamp(d.get("last_updated_at", 0), tz=timezone.utc).date().isoformat()
            datos[nombre] = {"cierre": float(d["usd"]), "variacion": round(float(d.get("usd_24h_change") or 0), 2),
                             "fecha": fecha}
    return datos


# ─────────────── FRED ───────────────
def _fred_serie(serie: str, timeout: int, hoy: date) -> dict | None:
    desde = (hoy - timedelta(days=21)).isoformat()
    r = requests.get(URL_FRED.format(serie=serie, desde=desde), timeout=timeout, headers=CABECERAS)
    r.raise_for_status()
    filas = []
    for fila in csv.reader(io.StringIO(r.text)):
        if len(fila) < 2:
            continue
        try:
            filas.append((fila[0], float(fila[1])))
        except ValueError:
            continue  # cabecera o "." (sin dato)
    if len(filas) < 2:
        return None
    (f_prev, previo), (f_ult, ultimo) = filas[-2], filas[-1]
    return {"cierre": ultimo, "variacion": _variacion(ultimo, previo), "fecha": f_ult}


def proveedor_fred(simbolos: dict[str, str], timeout: int) -> dict[str, dict]:
    from concurrent.futures import ThreadPoolExecutor
    hoy = datetime.now(timezone.utc).date()
    datos = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futuros = {n: pool.submit(_fred_serie, s, timeout, hoy) for n, s in simbolos.items()}
        for nombre, f in futuros.items():
            try:
                d = f.result()
                if d:
                    datos[nombre] = d
            except Exception as exc:
                log.info("FRED %s: %s", simbolos[nombre], exc)
    return datos


# ─────────────── Stooq ───────────────
def proveedor_stooq(simbolos: dict[str, str], timeout: int) -> dict[str, dict]:
    datos = {}
    for nombre, simbolo in simbolos.items():
        r = requests.get(URL_STOOQ.format(simbolo=quote(simbolo)), timeout=timeout, headers=CABECERAS)
        if r.status_code in (403, 404, 429):
            raise Bloqueado(f"HTTP {r.status_code}")
        r.raise_for_status()
        for fila in csv.DictReader(io.StringIO(r.text)):
            try:
                apertura, cierre = float(fila["Open"]), float(fila["Close"])
            except (KeyError, ValueError, TypeError):
                continue
            datos[nombre] = {"cierre": cierre, "variacion": _variacion(cierre, apertura), "fecha": fila.get("Date", "")}
    return datos


PROVEEDORES = {
    "yahoo": ("Yahoo Finance", proveedor_yahoo),
    "coingecko": ("CoinGecko", proveedor_coingecko),
    "fred": ("FRED (Fed de St. Louis)", proveedor_fred),
    "stooq": ("Stooq", proveedor_stooq),
}


def cotizaciones(timeout: int = 12) -> list[dict]:
    resultados: dict[str, dict] = {}
    for clave in ORDEN_PROVEEDORES:
        etiqueta, funcion = PROVEEDORES[clave]
        pendientes = {n: sim[clave] for n, _, sim in INSTRUMENTOS if n not in resultados and clave in sim}
        if not pendientes:
            continue
        try:
            obtenidos = funcion(pendientes, timeout)
        except Exception as exc:
            log.warning("Proveedor %s no disponible: %s", etiqueta, exc)
            continue
        for nombre, dato in obtenidos.items():
            resultados[nombre] = {**dato, "proveedor": etiqueta}
        log.info("Mercados: %s aportó %d de %d", etiqueta, len(obtenidos), len(pendientes))
    filas = [{"nombre": n, "grupo": g, **resultados[n]} for n, g, _ in INSTRUMENTOS if n in resultados]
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
