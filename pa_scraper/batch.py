"""Run many (rubro, ciudad, provincia) combos in one go, rate-limited,
useful for building a lead list across several categories/cities at once."""

import csv
import logging
import time
import random

from .fetch import fetch_search_page
from .export import to_json, to_csv
from .models import Business

logger = logging.getLogger("pa_scraper")


def load_targets_csv(path: str) -> list[tuple[str, str, str]]:
    """CSV with columns: rubro,ciudad,provincia (header required)."""
    targets = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            targets.append((row["rubro"].strip(), row["ciudad"].strip(), row["provincia"].strip()))
    return targets


def run_batch(
    targets: list[tuple[str, str, str]],
    delay_range: tuple[float, float] = (2.0, 4.0),
) -> list[Business]:
    all_businesses: list[Business] = []
    for i, (rubro, ciudad, provincia) in enumerate(targets, 1):
        logger.info("[%d/%d] %s en %s, %s", i, len(targets), rubro, ciudad, provincia)
        try:
            businesses, total = fetch_search_page(rubro, ciudad, provincia)
            logger.info("  -> %d resultados (total en el sitio: %s)", len(businesses), total)
            all_businesses.extend(businesses)
        except Exception as exc:
            logger.error("  -> fallo: %s", exc)
        if i < len(targets):
            time.sleep(random.uniform(*delay_range))
    return all_businesses
