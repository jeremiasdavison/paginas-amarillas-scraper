"""Run many (rubro, ciudad, provincia) combos in one go, rate-limited,
useful for building a lead list across several categories/cities at once."""

import csv
import logging
import time
import random

import requests

from .fetch import fetch_search_page, enrich_with_details
from .export import to_json, to_csv
from .models import Business

logger = logging.getLogger("pa_scraper")


def load_targets_csv(path: str) -> list[tuple[str, str, str]]:
    """CSV with columns: rubro,ciudad,provincia (header required)."""
    targets = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rubro = (row.get("rubro") or "").strip()
            ciudad = (row.get("ciudad") or "").strip()
            provincia = (row.get("provincia") or "").strip()
            if rubro and ciudad and provincia:
                targets.append((rubro, ciudad, provincia))
    return targets


def run_batch(
    targets: list[tuple[str, str, str]],
    delay_range: tuple[float, float] = (2.0, 4.0),
    proxy_url: str | None = None,
    details: bool = False,
) -> list[Business]:
    """proxy_url: static proxy applied to every search in the batch, e.g.
    "http://user:pass@host:port". For per-search IP rotation (recommended if
    you're running large batches) use the Apify actor instead — it rotates a
    fresh proxy per target via Apify Proxy.

    details: also fetch each business's profile page for hours/rating/keywords.
    Costs one extra request per business — on a batch this multiplies fast."""
    all_businesses: list[Business] = []
    session = requests.Session()
    for i, (rubro, ciudad, provincia) in enumerate(targets, 1):
        logger.info("[%d/%d] %s en %s, %s", i, len(targets), rubro, ciudad, provincia)
        try:
            businesses, total = fetch_search_page(rubro, ciudad, provincia, session=session, proxy_url=proxy_url)
            logger.info("  -> %d resultados (total en el sitio: %s)", len(businesses), total)
            all_businesses.extend(businesses)
        except Exception as exc:
            logger.error("  -> fallo: %s", exc)
        if i < len(targets):
            time.sleep(random.uniform(*delay_range))

    if details:
        enrich_with_details(all_businesses, session=session, proxy_url=proxy_url)

    return all_businesses
