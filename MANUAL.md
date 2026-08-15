# Manual de uso — pa-scraper

Scraper no oficial de [paginasamarillas.com.ar](https://www.paginasamarillas.com.ar) para generar listas de leads (nombre, teléfono, WhatsApp, email, web, dirección) por rubro y ciudad.

Repo: https://github.com/jeremiasdavison/paginas-amarillas-scraper

---

## 1. Instalación

Requiere Python 3.10 o superior.

```bash
git clone git@github.com:jeremiasdavison/paginas-amarillas-scraper.git
cd paginas-amarillas-scraper
pip install -r requirements.txt
```

Si vas a usar el modo `--full` (paginación completa), además:

```bash
playwright install chromium
```

Esto descarga un Chromium propio de Playwright (~150-300 MB), no usa tu navegador instalado.

---

## 2. Los tres modos

### Modo rápido (default)

Un pedido HTTP normal, sin browser. Trae hasta **15 resultados** por búsqueda (es el límite que el sitio renderiza en la primera página).

```bash
python -m pa_scraper.cli --rubro "plomeros" --ciudad "Rosario" --provincia "Santa Fe" --out plomeros.csv
```

### Modo completo (`--full`)

Usa un browser real (Chromium headless) para clickear "Siguiente" tantas veces como haga falta y traer más de 15 resultados. Más lento (~5-8 segundos por página adicional).

```bash
python -m pa_scraper.cli --rubro "plomeros" --ciudad "Rosario" --provincia "Santa Fe" --full --max-pages 5 --out plomeros.json
```

`--max-pages` limita cuántas páginas de 15 trae como máximo (default 10 = hasta 150 resultados).

### Modo batch

Corre muchas búsquedas de una, leyendo un CSV de entrada.

1. Armá un CSV con columnas `rubro,ciudad,provincia` (ver `example_targets.csv` en el repo como plantilla).
2. Corré:

```bash
python -m pa_scraper.batch_cli --targets mis_busquedas.csv --out leads.csv
```

Este modo siempre usa el modo rápido (15 resultados por búsqueda) — pensado para cubrir muchas combinaciones rubro+ciudad, no para agotar una sola búsqueda grande.

---

## 3. Formato de ciudad y provincia

Escribí ciudad y provincia como las dirías normalmente, con o sin acentos — el scraper arma el slug de URL automáticamente:

| Ejemplo válido | Se traduce a |
|---|---|
| `--ciudad "Rosario" --provincia "Santa Fe"` | `rosario-santa-fe` |
| `--ciudad "Neuquén" --provincia "Neuquén"` | `neuquen-neuquen` |
| `--ciudad "Ciudad de Buenos Aires" --provincia "Buenos Aires"` | `ciudad-de-buenos-aires-buenos-aires` |

Si una búsqueda te da 0 resultados y sabés que el rubro existe en esa ciudad, probá variantes del nombre de la ciudad (con/sin "Ciudad de", con/sin el nombre completo de la provincia) — el sitio es estricto con ese slug.

---

## 4. Qué trae cada resultado

| Campo | Descripción |
|---|---|
| `id` | ID interno del listado en Páginas Amarillas |
| `name` | Nombre del negocio |
| `category` | El rubro que buscaste |
| `phones` | Lista de teléfonos (separados por `;` en el CSV) |
| `whatsapp` | Link de WhatsApp si el negocio lo cargó |
| `email` | Email de contacto si está publicado |
| `website` | Sitio web si está publicado |
| `street`, `street_number` | Dirección |
| `locality` | Localidad tal como la muestra el sitio |
| `latitude`, `longitude` | Coordenadas |
| `profile_url` | Link a la ficha completa en Páginas Amarillas |
| `description` | Descripción del negocio |
| `slogan` | Slogan / frase de la empresa |
| `logo_url` | Logo del negocio |
| `photos` | Fotos publicadas (separadas por `;` en el CSV) |
| `facebook`, `instagram`, `tiktok` | Redes sociales si las cargaron |
| `google_maps` | Link a su ficha de Google |
| `search_term`, `search_location` | Qué búsqueda generó esta fila (útil en `leads.csv` de un batch) |

No todos los negocios cargan todos los campos — es normal ver `whatsapp`, `email` o `website` vacíos.

### Campos extra con `--details`

Estos cuatro campos **no vienen** en una búsqueda normal, solo en la ficha individual de cada empresa:

| Campo | Descripción |
|---|---|
| `opening_hours` | Horarios de atención, ej: `Lunes 12:00-16:00, 20:00-23:30; Martes ...` |
| `rating` | Puntaje de reseñas (vacío si el negocio no tiene ninguna) |
| `review` | Reseña destacada |
| `keywords` | Servicios/rubros que declara el negocio |
| `videos` | Videos publicados, si tiene |

Para traerlos agregá `--details`:

```bash
python -m pa_scraper.cli --rubro "restaurantes" --ciudad "Rosario" --provincia "Santa Fe" --details --out restaurantes.csv
```

**Ojo con el costo**: cuesta un pedido extra por cada empresa. Una búsqueda de 15 resultados pasa de 1 pedido a 16, y tarda ~30 segundos en vez de 1. En un batch grande esto se multiplica mucho — usalo cuando realmente necesites los horarios o el rating, no por defecto.

En una prueba real sobre 15 restaurantes: los 15 tenían horarios y keywords, pero solo 8 tenían rating (el resto simplemente no tiene reseñas cargadas en el sitio).

---

## 5. Salida: CSV o JSON

El formato lo define la extensión de `--out`:

- `--out leads.csv` → CSV, abrible directo en Excel/Sheets.
- `--out leads.json` → JSON, mejor si vas a procesar los datos con código.

**Nota de seguridad**: las celdas del CSV que empiezan con `=`, `+`, `-` o `@` se escapan automáticamente (se les antepone una comilla) para evitar que Excel/Sheets las interprete como fórmulas. Es un detalle técnico, no necesitás hacer nada — pero si ves un campo con una comilla `'` al principio que no esperabas, es por eso, no es un error de scraping.

---

## 6. Límites a tener en cuenta

- El sitio no tiene rate limit oficial publicado. El scraper ya viene con delays conservadores por defecto (2-4 segundos entre búsquedas en modo batch, reintentos con backoff en HTTP), no hace falta tocarlos.
- `robots.txt` del sitio solo bloquea `/trafico/*` — el resto está permitido para crawlers, pero usalo con criterio: es una herramienta de generación de leads propios, no un martillo para bajar el sitio.
- Modo `--full`: cada página adicional tarda ~2.5-5 segundos (Playwright espera a que la SPA renderice). Para 150 resultados (`--max-pages 10`) contá con 1-2 minutos por búsqueda.
- Modo `--details`: suma ~2 segundos por empresa (un pedido extra más su delay). 15 resultados tardan ~30 segundos.
- Es un proyecto no oficial, no afiliado a Páginas Amarillas / Gurú Soluciones. Revisá los Términos y Condiciones del sitio antes de usos comerciales a gran escala.

---

## 7. Proxy (si vas a correr mucho volumen)

Por default, **todas** las búsquedas de una corrida salen desde la misma IP (la tuya en el CLI, o la del Actor en Apify). Eso está bien para uso ocasional, pero es lo primero que te va a hacer terminar bloqueado si corrés cientos de búsquedas seguidas — nunca lo probé a esa escala, así que no sé con certeza qué límite tiene el sitio, pero es el riesgo más obvio.

**Con el CLI / batch**, un proxy propio (estático, el mismo para todas las búsquedas):

```bash
python -m pa_scraper.cli --rubro "plomeros" --ciudad "Rosario" --provincia "Santa Fe" --proxy "http://user:pass@host:port" --out plomeros.csv
python -m pa_scraper.batch_cli --targets example_targets.csv --proxy "http://user:pass@host:port" --out leads.csv
```

**Con el Actor de Apify**, activá el campo de proxy en el input (`proxyConfiguration`, apagado por default) — rota automáticamente una IP distinta por cada búsqueda usando [Apify Proxy](https://docs.apify.com/platform/proxy), sin que tengas que conseguir un proxy por tu cuenta. Necesitás que tu plan de Apify lo incluya.

Ninguno de los dos rota IP a mitad de una búsqueda — los reintentos de una misma búsqueda se quedan en la misma IP a propósito (rotar en medio de una secuencia de clicks se ve más sospechoso que mantener la sesión).

---

## 8. Actor de Apify

El repo incluye un wrapper para correr esto como Actor de [Apify](https://apify.com) (útil si querés correrlo en la nube sin mantener tu propia máquina prendida).

Input del actor:
- `targets`: lista de `{"rubro": "...", "ciudad": "...", "provincia": "..."}`, o los campos `rubro`/`ciudad`/`provincia` sueltos para una búsqueda simple.
- `useBrowser`: `true` para modo completo (más lento, más resultados).
- `maxPages`: tope de páginas por búsqueda en modo browser.
- `includeDetails`: `true` para traer horarios, rating, reseña y keywords (1 request extra por empresa, ver sección 4). Apagado por default.
- `proxyConfiguration`: proxy de Apify (ver sección 7). Apagado por default.

Para publicarlo en tu cuenta de Apify:

```bash
npm install -g apify-cli
apify login
apify push
```

Si querés probarlo en tu máquina antes de publicarlo (recomendado): la imagen base de Apify solo existe para `linux/amd64`. En Mac con chip Apple Silicon, buildeala y corréla con `--platform linux/amd64`:

```bash
docker build --platform linux/amd64 -t pa-scraper-actor .
docker run --platform linux/amd64 --rm \
  -e APIFY_LOCAL_STORAGE_DIR=/storage -e APIFY_IS_AT_HOME=0 \
  -v "$(pwd)/apify_storage:/storage" \
  pa-scraper-actor
```
(con `apify_storage/key_value_stores/default/INPUT.json` seteado a mano, ver ejemplo en `.actor/input_schema.json`). En la nube de Apify esto no hace falta, sus workers ya son amd64.

---

## 9. Problemas comunes

**"No __NEXT_DATA__ found" / 0 resultados en una ciudad que sabés que tiene negocios**
Revisá el slug de ciudad+provincia (sección 3). Si persiste, el sitio puede haber cambiado su estructura — abrí un issue en el repo.

**`--full` se queda en 15 resultados**
Asegurate de tener Chromium instalado (`playwright install chromium`). Si el problema persiste, el sitio pudo haber cambiado el selector del botón "Siguiente" — es un punto frágil documentado en `AGENTS.md`.

**Error de Playwright al usar `--full`**
Corré `pip install playwright && playwright install chromium`. El modo rápido (sin `--full`) no necesita esto.

**El Actor de Apify falla con un error de proxy/credenciales aunque no activaste `proxyConfiguration`**
No debería pasar — el código ya tiene un guard explícito para ese caso (ver `AGENTS.md`, regla 7). Si lo ves, es un bug: abrí un issue.

---

## 10. Licencia y responsabilidad

MIT — código libre de usar, modificar y redistribuir. Es un proyecto de generación de leads/investigación de mercado; el uso que le des (frecuencia, volumen, fines comerciales) es responsabilidad de quien lo corre, no del autor del código.
