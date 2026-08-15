import argparse
import logging

from .batch import load_targets_csv, run_batch
from .export import to_json, to_csv

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("pa_scraper")


def main():
    parser = argparse.ArgumentParser(
        description="Corre muchas busquedas (rubro,ciudad,provincia) desde un CSV de entrada."
    )
    parser.add_argument("--targets", required=True, help="CSV con columnas: rubro,ciudad,provincia")
    parser.add_argument("--out", default="resultados.json", help="Archivo de salida (.json o .csv)")
    parser.add_argument(
        "--proxy",
        default=None,
        help='Proxy HTTP estatico aplicado a todo el batch, ej: "http://user:pass@host:port".',
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="Trae horarios, rating, resena, keywords y videos. Cuesta 1 request extra "
        "POR EMPRESA — en un batch grande esto multiplica mucho el total de requests.",
    )
    args = parser.parse_args()

    targets = load_targets_csv(args.targets)
    logger.info("Cargados %d targets", len(targets))
    businesses = run_batch(targets, proxy_url=args.proxy, details=args.details)

    if args.out.endswith(".csv"):
        to_csv(businesses, args.out)
    else:
        to_json(businesses, args.out)

    logger.info("Total: %d empresas guardadas en %s", len(businesses), args.out)


if __name__ == "__main__":
    main()
