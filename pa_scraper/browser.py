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


def _is_result_item(x) -> bool:
    # "mainAddress" is specific enough to PA's business-listing shape that it
    # won't false-positive on autocomplete suggestions, banners, breadcrumbs, etc.
    return isinstance(x, dict) and "id" in x and "name" in x and "mainAddress" in x


def _looks_like_results(obj) -> list[dict] | None:
    """Recursively look for a list of dicts shaped like PA business results."""
    if isinstance(obj, list):
        if obj and all(_is_result_item(x) for x in obj):
            return obj
        return None
    if isinstance(obj, dict):
        for value in obj.values():
            found = _looks_like_results(value)
            if found:
                return found
    return None


def _crawl_one(
    browser, rubro: str, ciudad: str, provincia: str, max_pages: int, page_wait_ms: int, proxy: dict | None = None
) -> list[Business]:
    """Runs one search against an already-launched Playwright browser.

    proxy, if given, is a Playwright proxy dict (e.g. {"server": "http://host:port",
    "username": "...", "password": "..."}) applied at the *context* level, not the
    browser level — that's what lets crawl_many() rotate IP per search while still
    launching Chromium only once for the whole batch.
    """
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

    context = browser.new_context(user_agent=DEFAULT_HEADERS["User-Agent"], locale="es-AR", proxy=proxy)
    try:
        page = context.new_page()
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

        # Can't target this by accessible role/name: the site wraps the
        # "Siguiente" label in a <span aria-hidden="true">, which hides it
        # from accessibility-tree-based locators like get_by_role/get_by_text.
        # ".page-item-next" is the stable hook (seen in the raw HTML pager).
        #
        # is_visible() checks the DOM immediately, it does not wait — the
        # page_wait_ms sleeps above/below are what give the SPA time to render.
        next_button = page.locator("li.page-item-next a.page-link")

        pages_clicked = 0
        while pages_clicked < max_pages - 1:
            if total is not None and len(businesses) >= total:
                break
            try:
                if not next_button.is_visible():
                    break
                before = len(businesses)
                next_button.click(timeout=5000)
                page.wait_for_timeout(page_wait_ms)
                pages_clicked += 1
                if len(businesses) == before:
                    logger.info("No new results after clicking 'Siguiente' — stopping.")
                    break
            except PlaywrightTimeout:
                break
    finally:
        context.close()

    logger.info("Collected %d businesses for %r in %s (site reports total=%s)", len(businesses), rubro, search_location, total)
    return businesses


def crawl_all_pages(
    rubro: str,
    ciudad: str,
    provincia: str,
    max_pages: int = 10,
    headless: bool = True,
    page_wait_ms: int = 2500,
    proxy: dict | None = None,
) -> list[Business]:
    """Single-search convenience wrapper: launches its own browser, runs one
    search, closes it. For multiple searches use crawl_many — launching
    Chromium (~1-2s + real memory) per search adds up fast otherwise.

    proxy: Playwright proxy dict, e.g. {"server": "http://host:port"}."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        try:
            return _crawl_one(browser, rubro, ciudad, provincia, max_pages, page_wait_ms, proxy=proxy)
        finally:
            browser.close()


def crawl_many(
    targets: list[tuple[str, str, str]],
    max_pages: int = 10,
    headless: bool = True,
    page_wait_ms: int = 2500,
    proxy_urls: list[str | None] | None = None,
) -> list[list[Business]]:
    """Runs many (rubro, ciudad, provincia) searches against a single shared
    browser instance — one Chromium launch total instead of one per search.

    proxy_urls: optional list the same length as targets, one proxy server
    URL (e.g. "http://user:pass@host:port") per search, or None entries for
    no proxy on that search. Applied per-context (see _crawl_one), so IP can
    rotate between searches without relaunching Chromium — pass a fresh URL
    per target (Apify Proxy's new_url() does this) to spread requests across
    IPs instead of hammering the site from one address."""
    proxy_urls = proxy_urls or [None] * len(targets)
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        try:
            for (rubro, ciudad, provincia), proxy_url in zip(targets, proxy_urls):
                proxy = {"server": proxy_url} if proxy_url else None
                try:
                    results.append(_crawl_one(browser, rubro, ciudad, provincia, max_pages, page_wait_ms, proxy=proxy))
                except Exception as exc:
                    logger.error("Fallo la busqueda '%s' en %s, %s: %s", rubro, ciudad, provincia, exc)
                    results.append([])
        finally:
            browser.close()
    return results
