# 📰 Economía Global: repositorio diario de noticias económicas

Agregador automático que **todas las mañanas** recoge los titulares económicos de los principales periódicos, agencias, bancos centrales y organismos del mundo. Los **clasifica en 21 secciones y 127 subsecciones**, elimina duplicados, detecta qué noticias cubren varios medios a la vez y publica una **edición diaria** (HTML con buscador, Markdown y JSON), con una **hemeroteca** permanente.

```
47 fuentes · 6 idiomas · 4 bloques editoriales · 21 secciones · 127 subsecciones
```

---

## 1. Arquitectura

```
            ┌──────────────────────────── config/ ────────────────────────────┐
            │ fuentes.yaml (47 feeds)   secciones.yaml (taxonomía)   radar.yaml │
            └───────────────┬──────────────────────┬──────────────────────────┘
                            ▼                      ▼
 RSS / Atom / Google News ─► RECOLECTOR ─► CLASIFICADOR ─► DEDUPLICADOR ─► RELEVANCIA
   (descarga paralela,       (palabras clave      (misma noticia en      (cobertura cruzada,
    ventana de 30 h)          multilingües,        varios medios →        prioridad del medio,
                              multi-etiqueta)      «También en…»)         frescura)
                                                                              │
 Yahoo·FRED·CoinGecko·BCE ─► PANEL DE MERCADOS ───────────────────────────────┤
                                                                              ▼
                                                                         PUBLICADOR
                                         docs/index.html · ediciones/AAAA-MM-DD/ · datos/*.json
```

| Módulo | Función |
|---|---|
| `noticias/recolector.py` | Descarga concurrente de feeds, normaliza fechas, limpia HTML y recorta extractos |
| `noticias/clasificador.py` | Puntúa cada noticia contra la taxonomía: titular 3 pts, resumen 1 pt, afinidad de la fuente 2 o 3 pts. Umbral de entrada: 3 |
| `noticias/deduplicador.py` | Agrupa titulares casi idénticos (Jaccard ≥ 0,5), conserva la versión del medio más prioritario y calcula la relevancia |
| `noticias/mercados.py` | Panel con índices, divisas, materias primas, bonos y cripto. Proveedores en cascada: Yahoo Finance, CoinGecko, FRED (Fed de St. Louis) y Stooq. Más los cambios oficiales del BCE |
| `noticias/publicador.py` | Construye la edición y escribe HTML, Markdown, JSON e índice de hemeroteca |
| `plantillas/` | Plantillas Jinja2 (edición HTML responsive con modo oscuro, Markdown y hemeroteca) |

---

## 2. Taxonomía editorial

Cada noticia puede aparecer en **varias secciones** a la vez. Ejemplo: *«El BCE sube tipos y el euro se dispara»* aparece en **Europa › Zona euro** y en **Mercados monetarios › Bancos centrales**.

### 🧭 Bloque A: Panorama geográfico

| Sección | Subsecciones |
|---|---|
| 🌐 **Internacional** | Organismos multilaterales (FMI, BM, OCDE, OMC, BPI) · Comercio internacional y aranceles · Cadenas de suministro y logística · Geopolítica, sanciones y conflictos · Perspectivas y previsiones globales |
| 🇪🇺 **Europa** | Zona euro y BCE · Instituciones y regulación UE · Reino Unido · Alemania · Francia · España · Italia · Portugal, Benelux e Irlanda · Nórdicos y Suiza · Europa Central y del Este |
| 🌎 **América y Estados Unidos** | EE. UU.: economía y Fed · EE. UU.: Casa Blanca, Congreso y Tesoro · Canadá · México · Brasil · Argentina · Chile, Perú, Colombia y región andina · Centroamérica y Caribe · Uruguay y Paraguay |
| 🌏 **Asia-Pacífico** | China · Hong Kong y Taiwán · Japón · India y Sur de Asia · Corea del Sur · Sudeste Asiático (ASEAN) · Australia y Nueva Zelanda |
| 🕌 **Medio Oriente** | Países del Golfo (CCG) · Israel · Irán e Irak · Turquía · Egipto, Levante y Norte de África · OPEP+ y geopolítica del crudo |
| 🌍 **África** *(nueva)* | Sudáfrica · Nigeria y África Occidental · África Oriental · Recursos naturales africanos |

### 🏭 Bloque B: Sectores e industrias

| Sección | Subsecciones |
|---|---|
| 💻 **Tecnológicas** | Big Tech · Inteligencia artificial · Semiconductores · Telecomunicaciones y medios · Ciberseguridad y datos · Startups y capital riesgo · Fintech y pagos · Regulación y antimonopolio tecnológico |
| 🌾 **Agroalimentarias** | Granos y oleaginosas · Productos tropicales (café, cacao, azúcar, algodón) · Ganadería y cárnicos · Lácteos y pesca · Fertilizantes, semillas y maquinaria · Clima y cosechas · Seguridad alimentaria · Industria de alimentos y bebidas |
| 🏭 **Industrias tradicionales** | Automoción y vehículo eléctrico · Siderurgia y metalurgia · Química y farmacéutica industrial · Construcción, cemento e infraestructuras · Aeroespacial y defensa · Transporte, aerolíneas y naviero · Minería · Textil, lujo y bienes de consumo |
| 🛢️ **Energía y materias primas** *(nueva)* | Petróleo · Gas natural y GNL · Electricidad y renovables · Metales preciosos · Metales industriales · Minerales críticos y tierras raras · Carbón |
| 🏦 **Banca, seguros y gestión de activos** *(nueva)* | Banca comercial y de inversión · Seguros y reaseguros · Gestión de activos y fondos · Capital privado y crédito privado · Supervisión y regulación bancaria |
| 🏠 **Inmobiliario** *(nueva)* | Vivienda y precios · Hipotecas · Inmobiliario comercial y oficinas · Promotoras y crisis inmobiliaria china |
| 🛒 **Consumo, distribución y turismo** *(nueva)* | Distribución y gran consumo · Comercio electrónico · Turismo, hoteles y ocio |
| ♻️ **Sostenibilidad, clima y ESG** *(nueva)* | Finanzas verdes y bonos sostenibles · Mercados de carbono · Política climática y riesgo físico |

### 📊 Bloque C: Mercados y riesgo

| Sección | Subsecciones |
|---|---|
| ⚠️ **Riesgo país** | Calificaciones soberanas · Diferenciales, CDS y EMBI · Deuda, impagos y reestructuraciones · Programas y rescates del FMI · Riesgo político e institucional · Controles de capital y tipos de cambio múltiples |
| 💱 **Mercados monetarios** | Bancos centrales y política monetaria · Tipos de interés y curva · Divisas (Forex) · Liquidez, repo e interbancario · Inflación y expectativas · Monedas digitales de bancos centrales (CBDC) |
| 📈 **Mercados financieros** | Renta fija y bonos soberanos · Crédito corporativo y high yield · Derivados y volatilidad · Futuros de materias primas · Fondos, ETF y flujos · Mercados emergentes |
| 📊 **Bolsas** | Wall Street · Bolsas europeas · Bolsas asiáticas · Bolsas latinoamericanas · Resultados empresariales · Salidas a bolsa (OPV/IPO) · Fusiones y adquisiciones · Dividendos y recompras |
| 🪙 **Criptoactivos** *(nueva)* | Bitcoin, Ether y altcoins · Stablecoins y tokenización · Regulación y exchanges |

### 🏛️ Bloque D: Macroeconomía y políticas públicas *(nuevo)*

| Sección | Subsecciones |
|---|---|
| 📉 **Macroeconomía e indicadores** | PIB y crecimiento · Inflación y precios · Empleo y mercado laboral · PMI, producción y actividad · Consumo y confianza · Balanza de pagos y sector exterior |
| 🏛️ **Política fiscal y regulación** | Presupuestos y déficit · Impuestos y fiscalidad internacional · Deuda pública y Tesoro · Regulación económica y competencia · Pensiones y Estado del bienestar |

### ⭐ Bloques de portada (valor añadido)

| Bloque | Qué aporta |
|---|---|
| **Panel de mercados** | 43 instrumentos: 14 índices bursátiles, 7 divisas (incluido el índice dólar), 11 materias primas, 7 bonos soberanos, VIX, diferencial high yield, bitcoin y ether, con variación frente al cierre anterior. Cada dato indica su fuente y fecha. Más 16 cambios de referencia oficiales del BCE |
| **Lo más destacado** | Las 12 noticias con mayor **cobertura cruzada** (cuántos medios las publican), peso editorial y actualidad |
| **Mi radar** | Seguimiento personalizado de temas, países o empresas (`config/radar.yaml`) |
| **Comunicados oficiales** | Fed, BCE, Bank of England, FMI y BPI, separados de la prensa |
| **«También en…»** | Cada noticia enlaza las versiones de otros medios: sirve para contrastar enfoques |
| **Buscador y filtros** | Búsqueda instantánea sin tildes y filtro por idioma, sin servidor |
| **Transparencia** | Tabla de estado de cada fuente (activa o con error) en cada edición |
| **Hemeroteca + datos abiertos** | Todas las ediciones archivadas y un JSON por día, listos para análisis históricos |

---

## 3. Fuentes (47)

| Ámbito | Medios |
|---|---|
| Referencia mundial | Financial Times (2), Wall Street Journal (3), Bloomberg (3), Reuters, The Economist (2), CNBC (2), MarketWatch, BBC, The Guardian, Yahoo Finance |
| Europa | Expansión, El País, Cinco Días, elEconomista (ES) · Les Echos (FR) · Handelsblatt (DE) · Il Sole 24 Ore (IT) |
| América | Ámbito Financiero (AR) · Folha de S.Paulo (BR) · agregado latinoamericano |
| Asia-Pacífico | Nikkei Asia · South China Morning Post · The Economic Times · Caixin Global |
| Medio Oriente y África | Al Jazeera Economy · Arab News / The National / Gulf News · agregado africano |
| Temáticas | TechCrunch · OilPrice · MINING.COM · CoinDesk · agregados agroalimentarios (EN/ES) · agregados de riesgo soberano (EN/ES) |
| Oficiales | Reserva Federal · BCE · Bank of England · FMI · BPI |

Para los medios sin RSS abierto (Reuters, Nikkei, Caixin…) se usan consultas a **Google News RSS** (`tipo: google_news`). Además, 36 fuentes RSS tienen un **respaldo automático** (`respaldo_google_news`): si su feed falla, está bloqueado o llega vacío, se recurre a Google News y la tabla de estado lo indica. Los comunicados oficiales usan una ventana de 96 horas porque no se publican a diario.

**Política de contenidos:** solo se guardan el titular, el enlace, la fecha y un extracto de ≤ 300 caracteres que el propio medio publica en su feed. Siempre se enlaza al original y no se reproduce el texto completo de ningún artículo.

---

## 4. Estructura del repositorio

```
noticias-economicas/
├── config/
│   ├── secciones.yaml        ← taxonomía: bloques, secciones, subsecciones, palabras clave
│   ├── fuentes.yaml          ← catálogo de feeds y parámetros (ventana, topes, hilos)
│   └── radar.yaml            ← temas de seguimiento personal
├── noticias/                 ← motor en Python
│   ├── __main__.py           ← CLI: python -m noticias
│   ├── recolector.py  clasificador.py  deduplicador.py
│   ├── mercados.py    publicador.py    config.py  modelo.py  texto.py
├── plantillas/               ← edicion.html.j2 · edicion.md.j2 · archivo.html.j2
├── tests/                    ← pytest + generador de feeds ficticios para pruebas sin red
├── docs/                     ← SALIDA PUBLICADA (GitHub Pages)
│   ├── index.html            ← última edición
│   ├── ultima-edicion.md
│   ├── archivo.html          ← hemeroteca
│   ├── ediciones/AAAA-MM-DD/{index.html, edicion.md}
│   └── datos/AAAA/MM/AAAA-MM-DD.json · datos/indice.json
└── .github/workflows/edicion-diaria.yml   ← ejecución automática diaria
```

---

## 5. Uso

```bash
pip install -r requirements.txt
```

```bash
python -m noticias -v
```

Genera la edición de hoy en `docs/`. Otras opciones:

| Opción | Efecto |
|---|---|
| `--salida DIR` | Directorio de publicación |
| `--solo ft,reuters,bce` | Probar solo algunas fuentes |
| `--sin-mercados` | Omitir el panel de mercados |
| `--offline DIR` | Leer `DIR/<id>.xml` en lugar de la red (pruebas) |
| `--fecha 2026-12-01T07:00` | Fecha de referencia (para regenerar o probar) |

Demo sin conexión, con titulares **ficticios**:

```bash
python tests/fixtures/generar_fixtures.py 2026-12-01T07:00:00
```

```bash
python -m noticias --offline tests/fixtures --fecha 2026-12-01T08:00:00 --salida /tmp/demo
```

Pruebas:

```bash
python -m pytest -q
```

### Publicación automática (GitHub)

1. Sube el repositorio a GitHub.
2. **Settings › Pages**: *Deploy from a branch*, rama `main`, carpeta `/docs`.
3. El workflow `edicion-diaria.yml` se ejecuta **cada día a las 06:17 UTC** y, de lunes a viernes, también **a las 16:43 UTC** (cierre europeo). Hace commit de la edición y GitHub Pages la publica. También puede lanzarse a mano desde *Actions › Edición diaria › Run workflow*.

---

## 6. Personalización

- **Añadir una fuente:** nueva entrada en `config/fuentes.yaml` con `tipo: rss` y `url`, o con `tipo: google_news` y `consulta`. Asigna `secciones` (afinidad fuerte) o `afinidad` (débil).
- **Añadir una sección o subsección:** añádela en `config/secciones.yaml` con sus `palabras_clave`. No hace falta tocar código. Admite prefijos con `*` (`arancel*`).
- **Ajustar la sensibilidad:** constantes `UMBRAL`, `PESO_TITULAR`, `MAX_SECCIONES` en `noticias/clasificador.py`.
- **Seguir temas propios:** edita `config/radar.yaml`.
- **Panel de mercados completo:** crea una clave gratuita en https://fredaccount.stlouisfed.org/apikeys y guárdala en GitHub como secreto `FRED_API_KEY` (Settings › Secrets and variables › Actions). Para comprobar qué proveedores responden: Actions › Edición diaria › Run workflow › modo `diagnostico`.

---

## 7. Hoja de ruta sugerida

- **Resumen semanal y mensual** a partir de los JSON históricos (tendencias por sección, temas emergentes).
- **Resumen ejecutivo con IA** por sección (3 o 4 viñetas diarias) mediante un LLM, con traducción automática de titulares al español.
- **Agenda económica** (calendario de datos macro, reuniones de bancos centrales, resultados empresariales).
- **Boletín por correo o Telegram** con la portada y el radar.
- **Análisis de sentimiento** por sección y país, con un índice diario de «tono» del mercado.
- **Clasificación semántica** (embeddings) como complemento de las palabras clave para titulares ambiguos.
