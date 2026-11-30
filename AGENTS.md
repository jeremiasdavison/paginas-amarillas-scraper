# AGENTS.md

Instrucciones para agentes de código (Claude Code, Copilot, Cursor, etc.) que trabajen en este repo.

## Qué es esto

Scraper no oficial de `paginasamarillas.com.ar`. No hay API pública del sitio. La estrategia central es leer el JSON `__NEXT_DATA__` que Next.js ya renderiza server-side en cada búsqueda (`pa_scraper/parser.py::extract_next_data`), en vez de parsear HTML a mano. Ese JSON trae hasta 15 resultados por búsqueda, ya estructurados.

Para más de 15 resultados por búsqueda, el botón "Siguiente" del sitio es 100% client-side (no tiene URL propia — `href="#"`), así que `pa_scraper/browser.py` usa Playwright: abre un browser real, clickea el paginador y escucha las respuestas de red buscando JSON con forma de resultado de negocio (`_looks_like_results`).

## Arquitectura (no la rompas sin razón)

- `fetch.py` — modo rápido, un `requests.get()`, hasta 15 resultados. Sin browser. También `enrich_with_details()`, que trae los campos que solo existen en la ficha individual.
- `parser.py` — `parse_results()` para el payload de búsqueda, `parse_profile_details()` para la ficha. Ambos formatos comparten la misma forma de negocio, por eso `_parse_common()` los cubre a los dos.
- `browser.py` — modo completo con Playwright. `crawl_all_pages()` es una sola búsqueda (lanza y cierra su propio browser). `crawl_many()` corre N búsquedas contra **un solo** browser compartido — úsalo siempre que haya más de un target, lanzar Chromium por búsqueda cuesta ~1-2s + memoria real cada vez.
- `batch.py` — corre un CSV de `rubro,ciudad,provincia`, reutiliza una sola `requests.Session` entre búsquedas.
- `locations.py` — arma el slug de URL (`{ciudad}-{provincia}`, sin acentos). Si una ciudad no da resultados, sospechá primero del slug antes que del scraper.
- `apify_actor_main.py` — wrapper para correr esto como Actor de Apify (`.actor/`). Resuelve las URLs de Apify Proxy (async, `Actor.create_proxy_configuration`) *antes* de entrar a `asyncio.to_thread`, porque `crawl_many`/`fetch_search_page` son sync y no pueden `await` nada.
- `leads/` — pipeline de prospección B2B. Reusa `fetch.py` (y `browser.py` solo con `--full`) para el directorio, después visita el sitio propio de cada empresa. El email tiene que estar publicado ahí, literal: no se inventa ni se copia el de la ficha. Un país nuevo es un `SearchDirectory` registrado en `leads/directories.py`.

## Reglas concretas al tocar código

1. **Nunca hardcodees el endpoint de paginación real.** No existe uno documentado/estable — ya lo intenté (ver historial de commits) y el sitio lo cambia sin aviso. La solución soportada es Playwright + sniffing de red en `browser.py`.
2. **Selectores del sitio son frágiles a propósito, documentalos.** El botón "Siguiente" tiene su texto envuelto en `<span aria-hidden="true">`, así que `get_by_role`/`get_by_text` NO lo encuentran — usa el selector CSS `li.page-item-next a.page-link`. Si Playwright deja de avanzar de página, este es el primer sospechoso (re-verificar el HTML crudo con `curl` antes de tocar el código).
3. **Todo campo que venga del sitio es input no confiable.** `paginasamarillas.com.ar` es un directorio abierto — cualquiera registra su propio nombre de negocio. Si agregás un exportador nuevo (Excel, Sheets, lo que sea), replicá la sanitización de `export.py::_csv_safe` (CSV formula injection, CWE-1236) para cualquier celda que empiece con `= + - @` tab o CR.
4. **Reutilizá sesión/browser entre búsquedas.** `requests.Session()` y `playwright.chromium.launch()` son caros de recrear. Si agregás un nuevo punto de entrada que itera sobre varios targets (CLI, actor, lo que sea), pasale una sesión/browser compartido — no lo crees por dentro del loop. Ya se rompió esto dos veces (`batch.py`, `apify_actor_main.py`), no lo repitas.
5. **Verificá cambios contra el sitio real**, no solo con mocks. Este proyecto depende 100% del layout/JSON de un tercero — corré el CLI de verdad (`python -m pa_scraper.cli --rubro ... --ciudad ... --provincia ...`) antes de dar un cambio por bueno. Un cambio que "compila" pero nunca se probó contra `paginasamarillas.com.ar` no está terminado.
6. **Uso responsable, no lo conviertas en un martillo de DoS.** `robots.txt` del sitio solo bloquea `/trafico/*`; el resto está permitido para crawlers, pero eso no es luz verde para tirar requests sin límite. Respetá los delays existentes (ver "Límites" abajo) y no los bajes sin que el usuario lo pida explícitamente.
7. **No muevas horarios/rating al modo rápido "para que estén siempre".** No están en el payload de búsqueda: `openingHours` viene presente pero **siempre vacío** ahí, y `rating`/`reviews`/`listKeywords` directamente no existen. Solo aparecen en `/fichas/...`, o sea un request extra por empresa — por eso `--details`/`includeDetails` es opt-in y no el default. Verificado en vivo, no asumas lo contrario sin volver a mirar el JSON crudo.
8. **El `rating` real está en `reviews.rating`, no en `rating`.** El campo top-level `rating` de la ficha es `null` siempre (chequeado en varias fichas). El score que muestra el sitio sale de `reviews.rating`, que es `0` cuando nadie reseñó — por eso `parse_profile_details` normaliza el 0 a `None`.
9. **`Actor.create_proxy_configuration(actor_proxy_input=None)` NO significa "sin proxy".** Es un gotcha real del SDK de Apify (lo pisé en producción, ver `apify_actor_main.py`): si le pasás `None`, igual arma un `ProxyConfiguration()` default y llama `initialize()`, que explota sin `APIFY_TOKEN`/`APIFY_PROXY_PASSWORD`. Para "sin proxy" hay que pasar explícitamente `{"useApifyProxy": False}`. Si tocás la lógica de proxy, no borres ese guard.

## Límites y timeouts actuales (documentados, no mágicos)

| Qué | Valor | Dónde |
|---|---|---|
| Resultados por página SSR (modo rápido) | 15, fijo por el sitio | `fetch.py` |
| Reintentos HTTP | 3 | `fetch_search_page(max_retries=3)` |
| Timeout por request HTTP | 20s | `fetch_search_page(timeout=20)` |
| Backoff entre reintentos | 1.5–3.5s × intento (o `Retry-After` si el sitio responde 429) | `fetch.py` |
| Delay entre búsquedas en batch | 2–4s aleatorio | `batch.py::run_batch` |
| Timeout de navegación (Playwright) | 30s | `browser.py::_crawl_one` |
| Espera post-click/post-load (Playwright) | 2.5s fijo | `page_wait_ms=2500` |
| Timeout de click en "Siguiente" | 5s | `browser.py` |
| Páginas máximas por búsqueda (`--full`) | 10 (CLI), 5 (Actor Apify) por default, configurable | `cli.py`, `.actor/input_schema.json` |
| Disallow de robots.txt | Solo `/trafico/*` | verificado en vivo, no hardcodeado en el código |
| Proxy | Ninguno por default (opt-in) | `--proxy` (CLI/batch, estático), `proxyConfiguration` (Actor, Apify Proxy con rotación por búsqueda) |
| Requests con `--details` | 1 extra **por empresa** (15 resultados → 16 requests) | `fetch.py::enrich_with_details` |
| Delay entre fichas (`--details`) | 1–2.5s aleatorio | `enrich_with_details(delay_range=(1.0, 2.5))` |

No hay rate limit oficial publicado por Páginas Amarillas — los valores de arriba son conservadores, elegidos para no generar tráfico agresivo, no medidos contra un límite documentado del sitio. Sin proxy, todo el tráfico sale de una sola IP; a volumen alto eso no está probado contra ningún bloqueo real del sitio (nunca lo activamos a esa escala).

## Cómo probar un cambio

```bash
pip install -r requirements.txt
playwright install chromium   # solo si tocaste browser.py

# modo rápido
python -m pa_scraper.cli --rubro "plomeros" --ciudad "Rosario" --provincia "Santa Fe" --out /tmp/test.json

# modo completo (paginacion real)
python -m pa_scraper.cli --rubro "plomeros" --ciudad "Rosario" --provincia "Santa Fe" --full --max-pages 3 --out /tmp/test_full.json

# batch
python -m pa_scraper.batch_cli --targets example_targets.csv --out /tmp/test_batch.csv

# con horarios/rating/keywords (1 request extra por empresa)
python -m pa_scraper.cli --rubro "restaurantes" --ciudad "Ciudad de Buenos Aires" --provincia "Buenos Aires" --details --out /tmp/test_details.csv
```

Si tocaste `browser.py`, corré el modo `--full` de verdad y confirmá con los logs que el conteo final se acerca al "total" que reporta el sitio (no se queda pegado en 15).

## No hagas esto

- No agregues un modo que ignore `robots.txt` o evada bloqueos anti-bot — no es el propósito del proyecto.
- No metas credenciales, tokens de Apify, ni nada sensible en el repo. Van en `.env` local o en variables de entorno del Actor, nunca committeados.
- No publiques el Actor a Apify (`apify push`) sin que el usuario lo pida explícitamente — es una acción pública/de cuenta.
