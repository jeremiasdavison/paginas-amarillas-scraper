# pa-scraper

Scraper no oficial de [paginasamarillas.com.ar](https://www.paginasamarillas.com.ar) para extraer datos de empresas por rubro y ciudad: nombre, teléfono, WhatsApp, email, sitio web, dirección y coordenadas.

No existe una API pública de Páginas Amarillas Argentina. Este proyecto lee el JSON `__NEXT_DATA__` que el sitio ya renderiza server-side en cada búsqueda (es una app Next.js), así que no hace falta parsear HTML frágil.

## Cómo funciona

- **Modo rápido (`fetch.py`)**: un `requests.get()` normal a la URL de búsqueda (`/buscar/{ciudad}-{provincia}/q/{rubro}/`) trae hasta 15 resultados por búsqueda, ya estructurados, sin necesidad de browser. Es el modo por defecto.
- **Modo completo (`browser.py`, flag `--full`)**: el botón "Siguiente" del sitio es 100% client-side (no tiene URL propia), así que para traer más de 15 resultados se usa Playwright: abre la página, clickea "Siguiente" y escucha las respuestas de red buscando las que tengan forma de resultado de negocio. Es más lento y requiere Chromium instalado.
- **Modo batch (`batch.py` / `batch_cli.py`)**: corre muchas combinaciones rubro+ciudad desde un CSV, con rate limiting entre requests.

## Instalación

```bash
pip install -r requirements.txt
playwright install chromium   # solo si vas a usar --full
```

## Uso

Una sola búsqueda (modo rápido, hasta 15 resultados):

```bash
python -m pa_scraper.cli --rubro "plomeros" --ciudad "Rosario" --provincia "Santa Fe" --out plomeros.csv
```

Búsqueda completa con paginación real (más lento):

```bash
python -m pa_scraper.cli --rubro "plomeros" --ciudad "Rosario" --provincia "Santa Fe" --full --max-pages 5 --out plomeros.json
```

Muchas búsquedas de una (ver `example_targets.csv`):

```bash
python -m pa_scraper.batch_cli --targets example_targets.csv --out leads.csv
```

Con proxy (recomendado para batches grandes — ver sección "Proxy" abajo):

```bash
python -m pa_scraper.cli --rubro "plomeros" --ciudad "Rosario" --provincia "Santa Fe" --proxy "http://user:pass@host:port" --out plomeros.csv
```

Con horarios, rating y demás (ver "Campos" abajo):

```bash
python -m pa_scraper.cli --rubro "restaurantes" --ciudad "Rosario" --provincia "Santa Fe" --details --out restaurantes.csv
```

## Pipeline de leads

`python -m pa_scraper.leads` arma una lista para outreach B2B. Busca en el directorio, se queda solo con fichas que tienen sitio propio, entra a ese sitio y exige que el email esté escrito ahí (texto visible o `mailto:`). No completa direcciones, no usa el email de la ficha y no manda correos.

Un segmento, una ciudad:

```bash
python -m pa_scraper.leads --rubro logistica --ciudad "buenos aires" --out leads.csv
```

Eso escribe `leads.csv` y, al lado, `descartados.csv`. `--ciudad "buenos aires"` busca Ciudad de Buenos Aires y se queda también con resultados del GBA. Alias sin provincia: `rosario`, `cordoba`, `mendoza`, `la plata`, `mar del plata`.

Varias ciudades, contra listas que ya contactaste, con un tope para no recorrer el directorio de más:

```bash
python -m pa_scraper.leads \
  --rubro logistica \
  --ciudad "buenos aires" \
  --lugar "Rosario,Santa Fe" \
  --lugar "Córdoba,Córdoba" \
  --exclude-emails exclude_emails.txt \
  --exclude-domains exclude_domains.txt \
  --exclude-csv enviados.csv \
  --exclude-csv cola_envio.csv \
  --max-leads 40 \
  --out leads.csv
```

Segmentos armados (el valor va en la columna `rubro`):

| `--rubro` | Qué busca |
|---|---|
| `agencias_marketing` | agencias de publicidad, medios y marketing |
| `logistica` | cargas, courier, mensajería, fletes, distribución |
| `pymes` | distribuidoras, mayoristas, importadoras, clínicas |

Cada fila de `leads.csv` tiene: `nombre`, `rubro`, `pais`, `ciudad`, `web`, `email`, `email_fuente` (la URL del sitio de ellos donde el email aparece), `mx_ok`, `telefono` (solo si está en el sitio), `tamaño_estimado`, `por_que_encaja`, `dato_personal`, `tiene_desarrollo`, `evidencia_desarrollo`, `descartado_motivo`.

`por_que_encaja` y `dato_personal` son frases copiadas del sitio, con la URL. Si el sitio no tiene una frase comprobable, la empresa va a `descartados.csv` y no se rellena con una suposición.

Se descarta, con el motivo en `descartados.csv`, cuando:

- no hay sitio propio, o el sitio no publica un email literal
- el único email es de una persona (`juan.perez@`, un Gmail con nombre) o es de otro dominio (el estudio que les hizo la web)
- el dominio del email no tiene registro MX
- en el sitio hay equipo de desarrollo o venden software / apps / IA (`tiene_desarrollo=true`)
- la señal es ambigua (`tiene_desarrollo=posible`): también queda fuera de `leads.csv`
- es una multinacional, una cadena grande o una franquicia de una marca grande
- el email o el dominio registrable (`foo.com.ar`, sin `www`) ya está en las listas de exclusión

Los descartados por desarrollo quedan en el CSV para poder auditarlos: la columna `evidencia_desarrollo` trae el fragmento del sitio.

El crawler de sitios usa un User-Agent identificable, demora entre pedidos al mismo host, reintenta, respeta `robots.txt` cuando puede leerlo y cachea las páginas en `.cache/leads` (no se commitea). Volver a correr el mismo segmento no vuelve a bajar lo que ya está en cache. Para chequear una muestra a mano:

```bash
python -m pa_scraper.leads.spotcheck --csv leads.csv --per-rubro 10
```

Otro país: hoy el único directorio registrado es `AR` (paginasamarillas.com.ar). Para sumar Chile, México, Colombia, Perú o Uruguay se implementa `SearchDirectory` en `pa_scraper/leads/directories.py` y se registra con `register_directory()`. El filtro de email, MX y equipo técnico no cambia. `--country AR` es el default. `--full` pagina el directorio argentino con Playwright (un solo browser, `--max-pages` por búsqueda); el modo normal usa la primera página server-side, que son 15 resultados.

## Campos

Vienen siempre, sin costo extra (ya están en el resultado de búsqueda):

`id, name, category, phones, whatsapp, email, website, street, street_number, locality, latitude, longitude, profile_url, description, slogan, logo_url, photos, facebook, instagram, tiktok, google_maps, search_term, search_location`

Solo con `--details` (o `includeDetails` en el Actor):

`opening_hours, rating, review, keywords, videos`

Estos últimos **no existen** en el payload de búsqueda — solo en la ficha individual de cada empresa — así que traerlos cuesta **un request extra por empresa**: una búsqueda de 15 resultados pasa de 1 a 16 requests. Por eso es opt-in.

Notas de los datos: `rating` sale de las reseñas del sitio y viene vacío cuando el negocio no tiene ninguna (en una muestra real, ~50% de los casos); `review` es la reseña destacada; `opening_hours` es un string plano tipo `"Lunes 12:00-16:00, 20:00-23:30; Martes ..."` para que sobreviva a un CSV sin columnas anidadas. En CSV, todas las listas (`phones`, `photos`, `keywords`, `videos`) se serializan separadas por `; `.

## Uso responsable

- Respeta el `robots.txt` del sitio (bloquea `/trafico/*`, el resto está permitido para crawlers).
- Este scraper trae solo datos de contacto públicos, ya visibles en el listado — no accede a áreas privadas ni evade autenticación.
- Rate-limitá tus corridas (los delays por defecto ya lo hacen) y no lo uses para reventar el sitio con tráfico.
- Es un proyecto no oficial y no está afiliado a Páginas Amarillas / Gurú Soluciones. Revisá los Términos y Condiciones del sitio antes de usos comerciales a gran escala; este código es para investigación de mercado, generación de leads propios y fines educativos.

## Proxy (opcional, recomendado para volumen)

Por default todas las requests salen desde una sola IP (la tuya, o la del Actor de Apify). Si vas a correr muchas búsquedas seguidas, eso es lo que más probablemente te haga terminar bloqueado o rate-limiteado por el sitio.

- **CLI / batch (`--proxy`)**: un proxy HTTP estático fijo, aplicado a todas las búsquedas. Sirve si tenés tu propio proxy o un servicio de terceros: `--proxy "http://user:pass@host:port"`.
- **Actor de Apify (`proxyConfiguration`)**: rota una IP distinta por cada búsqueda automáticamente vía [Apify Proxy](https://docs.apify.com/platform/proxy) — no hace falta un proxy propio, solo que tu plan de Apify lo incluya. Apagado por default (opt-in), activalo desde el campo de proxy en el input del Actor.

Ninguno de los dos modos rota IP *dentro* de una misma búsqueda (los reintentos de un `fetch_search_page` se quedan en la misma IP a propósito, para no verse más sospechoso) — rotan *entre* búsquedas distintas.

## Actor de Apify

El repo incluye un wrapper (`.actor/`, `Dockerfile`, `apify_actor_main.py`) para correrlo como Actor de Apify. Input: una lista de `targets` (`rubro`, `ciudad`, `provincia`) o una búsqueda simple, más `useBrowser` para paginación completa con Playwright e `includeDetails` para horarios/rating/keywords. Para publicarlo:

```bash
npm install -g apify-cli
apify login
apify push
```

Probado localmente: `apify_actor_main.py` corre limpio contra el SDK de Apify (modo rápido y `useBrowser`) y la imagen (`docker build --platform linux/amd64 .`) buildea y corre bien. Nota: la imagen base `apify/actor-python-playwright` solo se publica para `linux/amd64` — en Mac Apple Silicon, buildeala/corréla siempre con `--platform linux/amd64` (usa emulación, más lenta, pero funciona igual). En la nube de Apify no hace falta el flag, sus workers ya son amd64.

## Por qué existe

No hay API pública de Páginas Amarillas Argentina ni un actor listo en Apify para `.com.ar` (sí existen para España, Chile y Colombia). Este repo llena ese hueco y queda open source para quien lo necesite.

## Licencia

MIT — ver [LICENSE](LICENSE).
