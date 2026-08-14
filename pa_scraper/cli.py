import argparse
import logging

from .fetch import fetch_search_page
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
    args = parser.parse_args()

    if args.full:
        try:
            from .browser import crawl_all_pages
        except ImportError:
            parser.error(
                "--full requiere Playwright. Instala con: pip install playwright "
                "&& playwright install chromium"
            )
        businesses = crawl_all_pages(args.rubro, args.ciudad, args.provincia, max_pages=args.max_pages)
        logger.info("Obtenidos %d resultados con paginacion completa", len(businesses))
    else:
        businesses, total = fetch_search_page(args.rubro, args.ciudad, args.provincia)
        logger.info("Obtenidos %d resultados (el sitio reporta %s total; usa --full para traer mas)", len(businesses), total)

    if args.out.endswith(".csv"):
        to_csv(businesses, args.out)
    else:
        to_json(businesses, args.out)

    logger.info("Guardado en %s", args.out)


if __name__ == "__main__":
    main()
