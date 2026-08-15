import argparse
import logging

from .fetch import fetch_search_page, enrich_with_details
from .export import to_json, to_csv

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("pa_scraper")


def main():
    parser = argparse.ArgumentParser(
        description="Scraper no oficial de paginasamarillas.com.ar — extrae nombre, telefono, "
        "whatsapp, email, web y direccion de empresas por rubro y ciudad."
    )
    parser.add_argument("--rubro", required=True, help='Rubro/categoria a buscar, ej: "plomeros"')
    parser.add_argument("--ciudad", required=True, help='Ciudad, ej: "Rosario"')
    parser.add_argument("--provincia", required=True, help='Provincia, ej: "Santa Fe"')
    parser.add_argument(
        "--full",
        action="store_true",
        help="Usa Playwright para clickear 'Siguiente' y traer mas de 15 resultados "
        "(requiere: pip install playwright && playwright install chromium)",
    )
    parser.add_argument("--max-pages", type=int, default=10, help="Tope de paginas en modo --full")
    parser.add_argument("--out", default="resultados.json", help="Archivo de salida (.json o .csv)")
    parser.add_argument(
        "--proxy",
        default=None,
        help='Proxy HTTP a usar, ej: "http://user:pass@host:port". '
        "Util si vas a correr muchas busquedas seguidas y queres evitar pegarle "
        "siempre desde la misma IP. Un proxy estatico no rotativo, no confundir "
        "con Apify Proxy (eso es solo para el Actor, ver .actor/).",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="Trae tambien horarios, rating, resena destacada, keywords y videos. "
        "Estos datos solo estan en la ficha individual de cada empresa, asi que "
        "cuesta 1 request extra por empresa (una busqueda de 15 pasa de 1 a 16 requests).",
    )
    args = parser.parse_args()

    if args.full:
        try:
            from .browser import crawl_all_pages
        except ImportError:
            parser.error(
                "--full requiere Playwright. Instala con: pip install playwright "
                "&& playwright install chromium"
            )
        proxy = {"server": args.proxy} if args.proxy else None
        businesses = crawl_all_pages(args.rubro, args.ciudad, args.provincia, max_pages=args.max_pages, proxy=proxy)
        logger.info("Obtenidos %d resultados con paginacion completa", len(businesses))
    else:
        businesses, total = fetch_search_page(args.rubro, args.ciudad, args.provincia, proxy_url=args.proxy)
        logger.info("Obtenidos %d resultados (el sitio reporta %s total; usa --full para traer mas)", len(businesses), total)

    if args.details:
        enrich_with_details(businesses, proxy_url=args.proxy)

    if args.out.endswith(".csv"):
        to_csv(businesses, args.out)
    else:
        to_json(businesses, args.out)

    logger.info("Guardado en %s", args.out)


if __name__ == "__main__":
    main()
