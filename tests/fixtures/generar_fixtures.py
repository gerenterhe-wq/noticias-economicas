"""Genera feeds RSS FICTICIOS para pruebas y demos sin conexión.

Los titulares son inventados (no son noticias reales) y los enlaces apuntan a
example.com. Uso:  python tests/fixtures/generar_fixtures.py 2026-12-01T07:00:00
"""

import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

DIR = Path(__file__).parent

NOTICIAS = {
    "ft": ("en", [
        ("ECB signals pause in rate cuts as eurozone inflation edges up", "Lagarde said the governing council would remain data dependent."),
        ("China's exports beat forecasts despite new US tariffs", "Shipments to Southeast Asia offset weaker demand from the United States."),
        ("Saudi Arabia pushes Opec+ to extend oil output cuts", "Riyadh wants to support Brent prices above $70 a barrel."),
        ("Private credit funds face first big test as defaults rise", "Blackstone and Apollo report higher stress in leveraged loans."),
    ]),
    "wsj-mercados": ("en", [
        ("Stocks rally as Treasury yields fall after soft jobs report", "The S&P 500 and Nasdaq closed at records; the 10-year yield dropped 12 basis points."),
        ("Nvidia shares jump after earnings beat on AI chip demand", "Data center revenue rose sharply as hyperscalers expand spending."),
        ("Dollar slides to three-month low against the yen", "Traders bet the Bank of Japan will raise interest rates in December."),
    ]),
    "bloomberg-economia": ("en", [
        ("Fed's Powell says further rate cuts depend on inflation path", "The Federal Reserve chair spoke after the FOMC minutes were released."),
        ("Argentina's Milei secures new IMF program review as reserves grow", "The central bank bought dollars for the tenth straight week."),
        ("Moody's upgrades Turkey's sovereign rating on lower inflation", "The rating agency cited the central bank's tight monetary policy."),
        ("Japan's GDP contracts for second quarter, raising recession fears", "Consumer spending weakened as real wages fell."),
    ]),
    "reuters": ("en", [
        ("ECB signals pause in rate cuts as euro zone inflation edges higher", ""),
        ("Wheat futures surge as drought hits Black Sea crop forecasts", ""),
        ("Glencore and Anglo American in talks over copper mining merger", ""),
        ("Egypt secures $3 billion Gulf investment to ease currency crunch", ""),
    ]),
    "expansion": ("es", [
        ("El Ibex 35 cierra en máximos de 2008 impulsado por la banca", "Santander y BBVA lideran las subidas tras los resultados trimestrales."),
        ("La prima de riesgo de Italia cae a mínimos de quince años", "El diferencial del BTP frente al bund se estrecha a 85 puntos básicos."),
        ("Iberdrola invertirá 10.000 millones en redes eléctricas en Reino Unido", "La eléctrica refuerza su apuesta por las renovables y la electricidad regulada."),
    ]),
    "elpais-economia": ("es", [
        ("El paro baja en noviembre y la afiliación a la Seguridad Social marca récord", "El mercado laboral español suma 21,9 millones de afiliados."),
        ("El precio de la vivienda sube un 12 % y el alquiler toca nuevos máximos", "Las hipotecas se encarecen ligeramente por el repunte del euríbor."),
    ]),
    "handelsblatt": ("de", [
        ("Volkswagen kündigt weitere Werksschließungen in Deutschland an", "Der Autobauer reagiert auf die schwache Nachfrage nach Elektroautos."),
        ("Ifo-Index: Stimmung in der deutschen Wirtschaft hellt sich auf", "Die Industrie profitiert von niedrigeren Energiepreisen."),
    ]),
    "folha-mercado": ("pt", [
        ("Copom mantém Selic em 15% e sinaliza cortes em 2027", "O Banco Central do Brasil vê inflação mais controlada."),
        ("Ibovespa sobe com Petrobras e Vale após alta do petróleo", "O real se valorizou frente ao dólar."),
    ]),
    "scmp-business": ("en", [
        ("Hong Kong IPO market revives as Chinese tech giants list shares", "The Hang Seng index gained 2 per cent on the week."),
        ("PBOC cuts reserve requirement ratio to support property sector", "Developers such as Vanke welcomed the liquidity boost."),
    ]),
    "agro-mundial": ("en", [
        ("Cocoa prices hit record as Ivory Coast harvest disappoints", ""),
        ("Soybean exports from Brazil set new record on Chinese demand", ""),
        ("Fertilizer prices climb as potash supply tightens", ""),
    ]),
    "techcrunch": ("en", [
        ("OpenAI raises new funding round at record valuation", "The AI startup plans to expand data center capacity."),
        ("European fintech Revolut launches mortgage product in Spain", "The neobank targets younger customers."),
    ]),
    "riesgo-pais-es": ("es", [
        ("El riesgo país de Argentina perfora los 500 puntos básicos", ""),
        ("Fitch rebaja la calificación de Colombia por el deterioro fiscal", ""),
    ]),
    "coindesk": ("en", [
        ("Bitcoin tops $120,000 as spot ETF inflows accelerate", "Stablecoin supply also reached a new high."),
    ]),
    "fed": ("en", [
        ("Federal Reserve Board announces results of bank stress tests", "All large banks remain above minimum capital requirements."),
    ]),
}


def generar(ahora: datetime):
    for fuente, (idioma, items) in NOTICIAS.items():
        partes = [f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>{fuente} (FICTICIO)</title><language>{idioma}</language>']
        for i, (titulo, resumen) in enumerate(items):
            fecha = format_datetime(ahora - timedelta(hours=1 + i * 2 + len(fuente) % 3))
            partes.append(
                f"<item><title>{escape(titulo)}</title>"
                f"<link>https://example.com/{fuente}/{i}</link>"
                f"<description>{escape(resumen)}</description>"
                f"<pubDate>{fecha}</pubDate></item>")
        partes.append("</channel></rss>")
        (DIR / f"{fuente}.xml").write_text("".join(partes), encoding="utf-8")


if __name__ == "__main__":
    ref = datetime.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    generar(ref)
    print(f"Fixtures generados en {DIR}")
