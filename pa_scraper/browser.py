"""Deep pagination via a real browser.

paginasamarillas.com.ar server-renders only the first ~15 results per
search (embedded in __NEXT_DATA__, see pa_scraper.fetch). Clicking
"Siguiente" fires a client-side XHR/fetch to fill in the rest, and that
call isn't a stable, documented endpoint we can hit directly. Instead of
hardcoding a URL that may break on the next deploy, this module drives a
real headless browser, clicks through the pager, and sniffs every JSON
network response for objects that structurally look like search results
(a list of dicts with "id"/"name"/"mainAddress" keys) — the same shape
returned in __NEXT_DATA__["props"]["pageProps"]["results"].

Requires: pip install playwright && playwright install chromium
"""

import logging
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

from .fetch import build_search_url, DEFAULT_HEADERS
from .parser import extract_next_data, parse_results
from .models import Business

logger = logging.getLogger("pa_scraper")


def _looks_like_results(obj) -> list[dict] | None:
    """Recursively look for a list of dicts shaped like PA business results."""
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) and "id" in x and "name" in x for x in obj):
            return obj
        return None
    if isinstance(obj, dict):
        for value in obj.values():
            found = _looks_like_results(value)
            if found:
                return found
    return None


def crawl_all_pages(
    rubro: str,
    ciudad: str,
    provincia: str,
    max_pages: int = 10,
    headless: bool = True,
    page_wait_ms: int = 2500,
) -> list[Business]:
    url = build_search_url(rubro, ciudad, provincia)
    search_term = rubro
    search_location = f"{ciudad}, {provincia}"

    seen_ids: set[str] = set()
    businesses: list[Business] = []

    def _ingest(raw_items: list[dict]):
        fake_page_props = {"results": raw_items}
        for biz in parse_results(fake_page_props, search_term, search_location):
            if biz.id not in seen_ids:
                seen_ids.add(biz.id)
                businesses.append(biz)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page(user_agent=DEFAULT_HEADERS["User-Agent"], locale="es-AR")

        def on_response(response):
            if "application/json" not in (response.headers.get("content-type") or ""):
                return
            try:
                data = response.json()
            except Exception:
                return
            found = _looks_like_results(data)
            if found:
                _ingest(found)

        page.on("response", on_response)

        page.goto(url, wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(page_wait_ms)

        html = page.content()
        next_data = extract_next_data(html)
        if next_data:
            page_props = next_data.get("props", {}).get("pageProps", {})
            total = page_props.get("total", 0)
            _ingest(page_props.get("results") or [])
        else:
            total = None

        pages_clicked = 0
        while pages_clicked < max_pages - 1:
            if total is not None and len(businesses) >= total:
                break
            next_button = page.locator("text=Siguiente").first
            try:
                if not next_button.is_visible(timeout=2000):
                    break
                before = len(businesses)
                next_button.click()
                page.wait_for_timeout(page_wait_ms)
                pages_clicked += 1
                if len(businesses) == before:
                    logger.info("No new results after clicking 'Siguiente' — stopping.")
                    break
            except PlaywrightTimeout:
                break

        browser.close()

    logger.info("Collected %d businesses for %r in %s (site reports total=%s)", len(businesses), rubro, search_location, total)
    return businesses
