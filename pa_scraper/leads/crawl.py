"""Polite fetch of a company's own site.

One shared session, a per-host delay, a couple of retries, robots.txt when
it can be read, and a disk cache so a rerun does not hit the same URL again.
"""

import hashlib
import json
import logging
import random
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests

from .domains import is_http_url, origin_of, registrable_domain
from .extract import parse_html
from .models import CrawlOutcome, FetchedPage
from .textutil import fold

logger = logging.getLogger("pa_scraper.leads")

USER_AGENT = (
    "Mozilla/5.0 (compatible; PaScraperLeads/1.0; "
    "+https://github.com/jeremiasdavison/paginas-amarillas-scraper)"
)
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9,en;q=0.5",
}

_LINK_SCORES = (
    ("contacto", 10),
    ("contact", 10),
    ("equipo", 8),
    ("team", 7),
    ("empleo", 8),
    ("carrera", 8),
    ("trabaja", 7),
    ("sumate", 7),
    ("nosotros", 6),
    ("quienes", 6),
    ("about", 5),
    ("servicios", 6),
    ("services", 6),
    ("empresa", 4),
)
_GUESSES = ("/contacto", "/contacto.html", "/contact", "/nosotros", "/servicios")
_SKIP_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".zip", ".svg", ".css", ".js")
_SUCCESS_TTL = 7 * 24 * 3600
_ERROR_TTL = 12 * 3600
_MAX_BYTES = 1_500_000


class PageCache:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _key(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.root / digest[:2] / digest

    def get(self, url: str) -> tuple[dict, bytes] | None:
        base = self._key(url)
        meta_path = base.with_suffix(".json")
        if not meta_path.exists():
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        age = time.time() - float(meta.get("fetched_at") or 0)
        ttl = _SUCCESS_TTL if meta.get("status") == 200 and not meta.get("error") else _ERROR_TTL
        if age > ttl:
            return None
        body_path = base.with_suffix(".body")
        body = body_path.read_bytes() if body_path.exists() else b""
        return meta, body

    def put(self, url: str, status: int, final_url: str, body: bytes, error: str, content_type: str) -> None:
        base = self._key(url)
        base.parent.mkdir(parents=True, exist_ok=True)
        meta = {
            "url": url,
            "final_url": final_url,
            "status": status,
            "fetched_at": time.time(),
            "error": error,
            "content_type": content_type,
        }
        base.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
        if body:
            base.with_suffix(".body").write_bytes(body)


class PoliteCrawler:
    def __init__(
        self,
        cache_dir: str | Path = ".cache/leads",
        delay: tuple[float, float] = (1.0, 2.0),
        timeout: tuple[float, float] = (4.0, 10.0),
        session: requests.Session | None = None,
        sleeper=time.sleep,
        max_pages: int = 5,
    ):
        self.cache = PageCache(Path(cache_dir) / "pages")
        self.delay = delay
        self.timeout = timeout
        self.session = session or requests.Session()
        self.sleeper = sleeper
        self.max_pages = max_pages
        self._last: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}

    def crawl(self, start_url: str) -> CrawlOutcome:
        if not is_http_url(start_url):
            return CrawlOutcome([], error="url invalida")
        if not self._allowed(start_url):
            return CrawlOutcome([], blocked_by_robots=True)

        pages: list[FetchedPage] = []
        status, final_url, html, error = self._fetch(start_url)
        if status == 0:
            swapped = _swap_scheme(start_url)
            if swapped:
                status, final_url, html, error = self._fetch(swapped)
        if status and html and status < 400:
            pages.append(FetchedPage(final_url or start_url, html, status))
        elif not pages:
            # The homepage failed. Still try /contacto on the original origin
            # only when the host resolved and answered something other than a
            # transport error — a timeout means the host is not worth probing.
            if status == 0:
                return CrawlOutcome([], error=error or "sitio inaccesible")

        links = _interesting_links(pages[0].url, pages[0].html) if pages else []
        origin = origin_of(pages[0].url if pages else start_url)
        for guess in _GUESSES:
            if len(links) >= self.max_pages - 1:
                break
            links.append(origin.rstrip("/") + guess)

        seen = {_normalize_link(pages[0].url)} if pages else set()
        for link in links:
            if len(pages) >= self.max_pages:
                break
            norm = _normalize_link(link)
            if norm in seen or not is_http_url(link):
                continue
            seen.add(norm)
            if not self._allowed(link):
                continue
            status, final_url, html, _error = self._fetch(link)
            if status and html and status < 400:
                pages.append(FetchedPage(final_url or link, html, status))

        if not pages:
            return CrawlOutcome([], error=error or "sin html")
        return CrawlOutcome(pages=pages)

    def _allowed(self, url: str) -> bool:
        origin = origin_of(url)
        parser = self._robot_parser(origin)
        if parser is None:
            return True
        try:
            allowed = parser.can_fetch(USER_AGENT, url)
        except Exception:
            return True
        if not allowed:
            logger.info("robots.txt no permite %s", url)
        return allowed

    def _robot_parser(self, origin: str) -> RobotFileParser | None:
        if origin in self._robots:
            return self._robots[origin]
        status, _final, html, _error = self._fetch(origin.rstrip("/") + "/robots.txt")
        parser = RobotFileParser()
        if status == 200 and html and not html.lstrip().lower().startswith("<!doctype") and "<html" not in html[:200].lower():
            parser.parse(html.splitlines())
        else:
            parser.parse([])
        self._robots[origin] = parser
        return parser

    def _wait(self, url: str) -> None:
        host = urlparse(url).hostname or ""
        gap = random.uniform(*self.delay) if self.delay[1] > 0 else 0
        last = self._last.get(host, 0.0)
        wait_for = last + gap - time.monotonic()
        if wait_for > 0:
            self.sleeper(wait_for)
        self._last[host] = time.monotonic()

    def _fetch(self, url: str) -> tuple[int, str, str, str]:
        cached = self.cache.get(url)
        if cached is not None:
            meta, body = cached
            if meta.get("error"):
                return 0, meta.get("final_url") or url, "", meta.get("error") or "error"
            text = body.decode("utf-8", errors="replace")
            return int(meta.get("status") or 0), meta.get("final_url") or url, text, ""

        self._wait(url)
        response, error = self._request(url)
        if response is None:
            self.cache.put(url, 0, url, b"", error or "error", "")
            return 0, url, "", error or "error"

        body = _read_limited(response)
        ctype = (response.headers.get("content-type") or "").lower()
        status = response.status_code
        final_url = response.url or url
        try:
            response.close()
        except Exception:
            pass
        if status >= 400:
            self.cache.put(url, status, final_url, b"", f"http {status}", ctype)
            return status, final_url, "", f"http {status}"
        if body and "html" not in ctype and "text" not in ctype and not body.lstrip().startswith(b"<"):
            self.cache.put(url, status, final_url, b"", "no html", ctype)
            return status, final_url, "", "no html"
        text = body.decode("utf-8", errors="replace")
        self.cache.put(url, status, final_url, body, "", ctype)
        return status, final_url, text, ""

    def _request(self, url: str):
        last_error = "error"
        for attempt in (1, 2):
            try:
                response = self.session.get(
                    url,
                    headers=HEADERS,
                    timeout=self.timeout,
                    allow_redirects=True,
                    stream=True,
                )
                return response, ""
            except requests.exceptions.SSLError:
                try:
                    response = self.session.get(
                        url,
                        headers=HEADERS,
                        timeout=self.timeout,
                        allow_redirects=True,
                        stream=True,
                        verify=False,
                    )
                    logger.info("Certificado inválido, leído igual: %s", url)
                    return response, ""
                except requests.RequestException as exc:
                    last_error = type(exc).__name__
            except requests.Timeout:
                return None, "timeout"
            except requests.RequestException as exc:
                last_error = type(exc).__name__
                if attempt == 1:
                    self.sleeper(1.5)
                    continue
            break
        return None, last_error


def _read_limited(response) -> bytes:
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_content(8192):
        if not chunk:
            continue
        chunks.append(chunk)
        total += len(chunk)
        if total >= _MAX_BYTES:
            break
    return b"".join(chunks)


def _swap_scheme(url: str) -> str | None:
    if url.startswith("http://"):
        return "https://" + url[len("http://"):]
    if url.startswith("https://"):
        return "http://" + url[len("https://"):]
    return None


def _normalize_link(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/") or "/"
    return f"{parsed.scheme}://{parsed.netloc}{path}"


def _interesting_links(base_url: str, html: str) -> list[str]:
    _text, anchors, _emails, _phones = parse_html(html)
    base_reg = registrable_domain(urlparse(base_url).hostname or "")
    scored: list[tuple[int, str]] = []
    for label, href in anchors:
        absolute = urljoin(base_url, href)
        parsed = urlparse(absolute)
        if parsed.scheme not in ("http", "https"):
            continue
        if registrable_domain(parsed.hostname or "") != base_reg:
            continue
        lower = absolute.lower().split("?", 1)[0]
        if lower.endswith(_SKIP_EXT):
            continue
        blob = fold(f"{label} {parsed.path}")
        score = sum(weight for key, weight in _LINK_SCORES if key in blob)
        if score <= 0:
            continue
        scored.append((score, absolute.split("#", 1)[0]))
    scored.sort(key=lambda item: -item[0])
    out: list[str] = []
    seen: set[str] = set()
    for _score, link in scored:
        norm = _normalize_link(link)
        if norm in seen:
            continue
        seen.add(norm)
        out.append(link)
    return out
