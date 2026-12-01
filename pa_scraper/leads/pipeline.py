"""Run one segment: directory search, own-site visit, qualify, write CSVs."""

import csv
import json
import logging
import random
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import requests

from pa_scraper.export import _csv_safe

from .crawl import PoliteCrawler
from .dedupe import ExclusionSet, load_exclusions
from .directories import get_directory
from .domains import registrable_of_url
from .evaluate import MOTIVO_DUP, evaluate_listing
from .models import COLUMNS, Lead, Listing, empty_lead_from
from .mx import lookup_mx
from .places import in_search_area
from .qualify import giant_domain, giant_name
from .segments import Segment, resolve_segment
from .textutil import fold

logger = logging.getLogger("pa_scraper.leads")


@dataclass
class RunConfig:
    rubro: str
    places: list[tuple[str, str]]
    country: str = "AR"
    out: str = "leads.csv"
    discarded: str = "descartados.csv"
    email_files: list[str] = field(default_factory=list)
    domain_files: list[str] = field(default_factory=list)
    csv_files: list[str] = field(default_factory=list)
    max_leads: int = 40
    max_sites: int = 160
    cache_dir: str = ".cache/leads"
    proxy_url: str | None = None
    full: bool = False
    max_pages: int = 3
    summary_path: str | None = None
    search_delay: tuple[float, float] = (2.0, 4.0)
    site_delay: tuple[float, float] = (1.0, 2.0)


@dataclass
class RunResult:
    leads: int
    discarded: int
    sites_visited: int
    geo_fuera: int
    motivos: dict
    desarrollo_true: int
    desarrollo_posible: int
    out: str
    discarded_path: str


def run(
    config: RunConfig,
    *,
    directory=None,
    crawler=None,
    mx_lookup=None,
    sleeper=time.sleep,
    exclusion: ExclusionSet | None = None,
) -> RunResult:
    segment = resolve_segment(config.rubro)
    directory = directory or get_directory(config.country)
    exclusion = exclusion if exclusion is not None else load_exclusions(
        config.email_files, config.domain_files, config.csv_files
    )
    mx_lookup = mx_lookup or _cached_mx(Path(config.cache_dir) / "mx.json")
    if crawler is None:
        crawler = PoliteCrawler(cache_dir=config.cache_dir, delay=config.site_delay, sleeper=sleeper)

    listings, geo_fuera = _collect(config, directory, segment, sleeper)
    ordered = _interleave_by_city(listings)

    out_path = Path(config.out)
    discarded_path = Path(config.discarded)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    discarded_path.parent.mkdir(parents=True, exist_ok=True)

    motivos: Counter = Counter()
    leads_n = 0
    discarded_n = 0
    sites_visited = 0
    desarrollo_true = 0
    desarrollo_posible = 0
    seen: set[str] = set()
    seen_final: set[str] = set()

    with out_path.open("w", encoding="utf-8", newline="") as leads_file, discarded_path.open(
        "w", encoding="utf-8", newline=""
    ) as discarded_file:
        leads_writer = csv.DictWriter(leads_file, fieldnames=COLUMNS)
        discarded_writer = csv.DictWriter(discarded_file, fieldnames=COLUMNS)
        leads_writer.writeheader()
        discarded_writer.writeheader()

        for listing in ordered:
            if config.max_leads > 0 and leads_n >= config.max_leads:
                break
            key = _identity(listing)
            if key in seen:
                _emit(discarded_writer, discarded_file, _dup(listing))
                discarded_n += 1
                motivos[MOTIVO_DUP] += 1
                continue
            seen.add(key)

            site_reg = registrable_of_url(listing.website or "")
            needs_crawl = bool(listing.website) and not (
                giant_name(listing.nombre) or giant_domain(site_reg) or exclusion.blocks_domain(listing.website or "")
            )
            outcome = None
            if needs_crawl:
                if config.max_sites > 0 and sites_visited >= config.max_sites:
                    break
                sites_visited += 1
                logger.info("Sitio %d %s (%s)", sites_visited, listing.nombre, listing.website)
                try:
                    outcome = crawler.crawl(listing.website)
                except Exception as exc:
                    logger.warning("No se pudo leer %s: %s", listing.website, exc)
                    outcome = None

            lead = evaluate_listing(listing, outcome, segment, exclusion, mx_lookup)
            final_reg = registrable_of_url(lead.web) if lead.web else ""
            if final_reg and final_reg in seen_final and final_reg != key and not lead.descartado_motivo:
                lead.descartado_motivo = MOTIVO_DUP
            if final_reg:
                seen_final.add(final_reg)

            if lead.tiene_desarrollo == "true":
                desarrollo_true += 1
            elif lead.tiene_desarrollo == "posible":
                desarrollo_posible += 1

            if lead.descartado_motivo:
                _emit(discarded_writer, discarded_file, lead)
                discarded_n += 1
                motivos[lead.descartado_motivo] += 1
                logger.info("  descarte: %s", lead.descartado_motivo)
            else:
                _emit(leads_writer, leads_file, lead)
                leads_n += 1
                logger.info("  lead: %s", lead.email)

    result = RunResult(
        leads=leads_n,
        discarded=discarded_n,
        sites_visited=sites_visited,
        geo_fuera=geo_fuera,
        motivos=dict(motivos),
        desarrollo_true=desarrollo_true,
        desarrollo_posible=desarrollo_posible,
        out=str(out_path),
        discarded_path=str(discarded_path),
    )
    logger.info(
        "Listo %s: %d leads, %d descartados, %d sitios visitados. Motivos: %s",
        segment.rubro,
        result.leads,
        result.discarded,
        result.sites_visited,
        result.motivos,
    )
    if config.summary_path:
        Path(config.summary_path).write_text(
            json.dumps(
                {
                    "rubro": segment.rubro,
                    "leads": result.leads,
                    "descartados": result.discarded,
                    "sites_visited": result.sites_visited,
                    "geo_fuera": result.geo_fuera,
                    "motivos": result.motivos,
                    "desarrollo_true": result.desarrollo_true,
                    "desarrollo_posible": result.desarrollo_posible,
                    "out": result.out,
                    "discarded": result.discarded_path,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return result


def _collect(config: RunConfig, directory, segment: Segment, sleeper) -> tuple[list[Listing], int]:
    targets = [(keyword, city, prov) for city, prov in config.places for keyword in segment.keywords]
    session = requests.Session()
    listings: list[Listing] = []
    geo_fuera = 0
    browser = None
    playwright = None
    if config.full:
        browser, playwright = _launch_browser()
    try:
        for index, (keyword, city, prov) in enumerate(targets, 1):
            logger.info("[%d/%d] %s en %s, %s", index, len(targets), keyword, city, prov)
            try:
                found = directory.search(
                    keyword,
                    city,
                    prov,
                    session=session,
                    proxy_url=config.proxy_url,
                    browser=browser,
                    max_pages=config.max_pages if config.full else 1,
                )
            except Exception as exc:
                logger.error("Falló la búsqueda '%s' en %s: %s", keyword, city, exc)
                found = []
            for listing in found:
                listing.rubro = segment.rubro
                listing.pais = listing.pais or getattr(directory, "country_name", "")
                if not in_search_area(listing.localidad, city, prov):
                    geo_fuera += 1
                    continue
                listings.append(listing)
            if index < len(targets) and config.search_delay[1] > 0:
                sleeper(random.uniform(*config.search_delay))
    finally:
        if browser is not None:
            browser.close()
        if playwright is not None:
            playwright.stop()
    logger.info("Candidatos en el área: %d (fuera de zona: %d)", len(listings), geo_fuera)
    return listings, geo_fuera


def _launch_browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "El modo --full necesita Playwright. pip install playwright && playwright install chromium"
        ) from exc
    manager = sync_playwright().start()
    browser = manager.chromium.launch(headless=True)
    return browser, manager


def _interleave_by_city(listings: list[Listing]) -> list[Listing]:
    buckets: dict[str, list[Listing]] = {}
    order: list[str] = []
    for item in listings:
        if item.search_city not in buckets:
            order.append(item.search_city)
            buckets[item.search_city] = []
        buckets[item.search_city].append(item)
    out: list[Listing] = []
    while True:
        moved = False
        for key in order:
            if buckets[key]:
                out.append(buckets[key].pop(0))
                moved = True
        if not moved:
            return out


def _identity(listing: Listing) -> str:
    if listing.website:
        return registrable_of_url(listing.website) or fold(listing.nombre)
    return fold(listing.nombre) + "|" + fold(listing.localidad or listing.ciudad)


def _dup(listing: Listing) -> Lead:
    lead = empty_lead_from(listing)
    lead.web = listing.website or ""
    lead.descartado_motivo = MOTIVO_DUP
    return lead


def _emit(writer: csv.DictWriter, handle, lead: Lead) -> None:
    writer.writerow({key: _csv_safe(value) for key, value in lead.as_row().items()})
    handle.flush()


def _cached_mx(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    cache: dict[str, bool | None] = {}
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cache = raw
        except (OSError, json.JSONDecodeError):
            cache = {}

    def lookup(domain: str):
        key = (domain or "").strip().lower().rstrip(".")
        if key in cache:
            return cache[key]
        value = lookup_mx(key)
        # Don't cache an uncertain answer: a timeout should be retried next run.
        if value is not None:
            cache[key] = value
            path.write_text(json.dumps(cache), encoding="utf-8")
        return value

    return lookup
