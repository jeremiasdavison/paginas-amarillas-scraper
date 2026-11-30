"""Directory adapters.

Argentina is implemented on top of ``pa_scraper.fetch`` (first server-rendered
page) and, when a shared Playwright browser is passed in, ``browser._crawl_one``.
There is still no documented pagination endpoint — do not add one here.

To add a country, subclass ``SearchDirectory`` and ``register_directory`` it.
Candidate sites, not implemented:

- CL: https://www.paginasamarillas.cl
- MX: https://www.seccionamarilla.com.mx
- CO: https://www.paginasamarillas.com.co
- PE: https://www.paginasamarillas.pe
- UY: https://www.paginasamarillas.com.uy
"""

import logging

from .domains import is_own_website, normalize_website
from .models import Listing

logger = logging.getLogger("pa_scraper.leads")


class SearchDirectory:
    country_code = ""
    country_name = ""
    source_name = ""

    def search(
        self,
        keyword: str,
        ciudad: str,
        provincia: str,
        *,
        session=None,
        proxy_url: str | None = None,
        browser=None,
        max_pages: int = 1,
    ) -> list[Listing]:
        raise NotImplementedError(
            f"{self.source_name or self.country_code} no está implementado. "
            "Subclasá SearchDirectory y registralo con register_directory()."
        )


class PaginasAmarillasArgentina(SearchDirectory):
    country_code = "AR"
    country_name = "Argentina"
    source_name = "paginasamarillas.com.ar"

    def search(
        self,
        keyword: str,
        ciudad: str,
        provincia: str,
        *,
        session=None,
        proxy_url: str | None = None,
        browser=None,
        max_pages: int = 1,
    ) -> list[Listing]:
        from pa_scraper.fetch import build_search_url, fetch_search_page

        source_url = build_search_url(keyword, ciudad, provincia)
        if browser is not None and max_pages > 1:
            from pa_scraper.browser import _crawl_one

            proxy = {"server": proxy_url} if proxy_url else None
            businesses = _crawl_one(
                browser,
                keyword,
                ciudad,
                provincia,
                max_pages=max_pages,
                page_wait_ms=2500,
                proxy=proxy,
            )
        else:
            businesses, total = fetch_search_page(
                keyword, ciudad, provincia, session=session, proxy_url=proxy_url
            )
            logger.info("Directorio: %s en %s, %s → %d (el sitio dice %s)", keyword, ciudad, provincia, len(businesses), total)

        listings: list[Listing] = []
        for biz in businesses:
            website = normalize_website(biz.website)
            if website and not is_own_website(website):
                website = None
            listings.append(
                Listing(
                    nombre=biz.name or "",
                    website=website,
                    pais=self.country_name,
                    ciudad=ciudad,
                    provincia=provincia,
                    localidad=(biz.locality or "").strip(),
                    rubro="",  # filled by the pipeline with the segment id
                    keyword=keyword,
                    source_url=source_url,
                    search_city=ciudad,
                )
            )
        return listings


DIRECTORIES: dict[str, SearchDirectory] = {}


def register_directory(directory: SearchDirectory) -> None:
    code = (directory.country_code or "").upper()
    if not code:
        raise ValueError("SearchDirectory.country_code es obligatorio")
    DIRECTORIES[code] = directory


def get_directory(country_code: str) -> SearchDirectory:
    key = (country_code or "").upper()
    if key not in DIRECTORIES:
        known = ", ".join(sorted(DIRECTORIES)) or "(ninguno)"
        raise KeyError(
            f"No hay directorio cargado para {country_code}. Registrados: {known}. "
            "Para sumar un país, implementá SearchDirectory y llamá a register_directory()."
        )
    return DIRECTORIES[key]


register_directory(PaginasAmarillasArgentina())
