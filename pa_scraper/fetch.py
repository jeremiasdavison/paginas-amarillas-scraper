import time
import random
import logging
import requests

from .locations import slugify_location, slugify_keyword
from .parser import extract_next_data, parse_results, parse_profile_details
from .models import Business

logger = logging.getLogger("pa_scraper")

BASE_URL = "https://www.paginasamarillas.com.ar"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-AR,es;q=0.9",
}


def build_search_url(rubro: str, ciudad: str, provincia: str) -> str:
    locality = slugify_location(ciudad, provincia)
    keyword = slugify_keyword(rubro)
    return f"{BASE_URL}/buscar/{locality}/q/{keyword}/"


def fetch_search_page(
    rubro: str,
    ciudad: str,
    provincia: str,
    session: requests.Session | None = None,
    timeout: int = 20,
    max_retries: int = 3,
    delay_range: tuple[float, float] = (1.5, 3.5),
    proxy_url: str | None = None,
) -> tuple[list[Business], int]:
    """Fetches the first (server-rendered) results page for a rubro/ciudad
    search. Returns (businesses, total_results_reported_by_site).

    This only ever returns the first ~15 results the server renders — for
    more, use pa_scraper.browser.crawl_all_pages (needs Playwright).

    proxy_url: e.g. "http://user:pass@host:port". Applied even on a shared
    session — safe to pass a different proxy_url per call to rotate IPs
    across searches (see pa_scraper.batch / the Apify actor for that).
    """
    session = session or requests.Session()
    session.proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else {}
    url = build_search_url(rubro, ciudad, provincia)

    last_error = None
    for attempt in range(1, max_retries + 1):
        retry_after = None
        try:
            resp = session.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
            if resp.status_code == 429:
                retry_after = float(resp.headers.get("Retry-After", 10))
                logger.warning("429 rate-limited on %s (attempt %d) — backing off %.1fs", url, attempt, retry_after)
                last_error = requests.HTTPError("429 Too Many Requests", response=resp)
            else:
                resp.raise_for_status()
                data = extract_next_data(resp.text)
                if data is None:
                    logger.warning("No __NEXT_DATA__ found for %s (attempt %d)", url, attempt)
                    last_error = RuntimeError("__NEXT_DATA__ not found — page layout may have changed")
                else:
                    page_props = data.get("props", {}).get("pageProps", {})
                    businesses = parse_results(page_props, search_term=rubro, search_location=f"{ciudad}, {provincia}")
                    total = page_props.get("total", len(businesses))
                    return businesses, total
        except requests.RequestException as exc:
            last_error = exc
            logger.warning("Request failed for %s (attempt %d): %s", url, attempt, exc)

        if attempt < max_retries:
            time.sleep(retry_after if retry_after is not None else random.uniform(*delay_range) * attempt)

    raise last_error or RuntimeError(f"Failed to fetch {url}")


def enrich_with_details(
    businesses: list[Business],
    session: requests.Session | None = None,
    timeout: int = 20,
    delay_range: tuple[float, float] = (1.0, 2.5),
    proxy_url: str | None = None,
) -> list[Business]:
    """Fills in opening_hours, rating, review, keywords and videos by fetching
    each business's own profile page.

    This costs ONE EXTRA REQUEST PER BUSINESS — a 15-result search goes from 1
    request to 16. Those fields simply aren't in the search payload, so there's
    no cheaper way to get them. Failures are logged and skipped, never raised:
    a business without a reachable profile keeps the data it already had.

    Mutates and returns the same list."""
    session = session or requests.Session()
    session.proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else {}

    targets = [b for b in businesses if b.profile_url]
    logger.info("Enriqueciendo %d fichas (1 request extra por empresa)", len(targets))

    for i, biz in enumerate(targets, 1):
        try:
            resp = session.get(biz.profile_url, headers=DEFAULT_HEADERS, timeout=timeout)
            resp.raise_for_status()
            details = parse_profile_details(resp.text)
            if details:
                for key, value in details.items():
                    setattr(biz, key, value)
            else:
                logger.warning("Sin datos de ficha para %s (%s)", biz.name, biz.profile_url)
        except requests.RequestException as exc:
            logger.warning("Fallo la ficha de %s: %s", biz.name, exc)
        if i < len(targets):
            time.sleep(random.uniform(*delay_range))

    return businesses
