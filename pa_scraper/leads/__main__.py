"""python -m pa_scraper.leads --rubro logistica --ciudad "buenos aires" --out leads.csv"""

import argparse
import logging
import sys

from .pipeline import RunConfig, run
from .places import resolve_places
from .segments import SEGMENTS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Arma una lista de leads B2B desde Páginas Amarillas y el sitio de cada empresa. "
            "El email tiene que estar publicado en el sitio propio. No envía correos."
        )
    )
    parser.add_argument(
        "--rubro",
        required=True,
        help="Segmento: " + ", ".join(SEGMENTS) + ". También acepta un rubro literal del directorio.",
    )
    parser.add_argument("--ciudad", help='Ciudad. "buenos aires", "rosario", "cordoba" y "mendoza" no necesitan provincia.')
    parser.add_argument("--provincia", help="Provincia, si la ciudad no está en los alias.")
    parser.add_argument(
        "--lugar",
        action="append",
        default=[],
        help='Repetible. "Ciudad,Provincia". Se suma a --ciudad.',
    )
    parser.add_argument("--country", default="AR", help="País del directorio. Hoy: AR.")
    parser.add_argument("--out", default="leads.csv", help="CSV de leads que pasan los filtros.")
    parser.add_argument("--discarded", default=None, help="CSV de descartados. Por defecto, descartados.csv al lado de --out.")
    parser.add_argument("--exclude-emails", action="append", default=[], help="Txt con un email por línea.")
    parser.add_argument("--exclude-domains", action="append", default=[], help="Txt con un dominio por línea.")
    parser.add_argument("--exclude-csv", action="append", default=[], help="CSV ya contactado o en cola (se leen emails y URLs).")
    parser.add_argument("--max-leads", type=int, default=40, help="Corta al llegar a esta cantidad de leads buenos. 0 = sin tope.")
    parser.add_argument("--max-sites", type=int, default=160, help="Tope de sitios propios a visitar. 0 = sin tope.")
    parser.add_argument("--cache-dir", default=".cache/leads", help="Cache de páginas y de MX.")
    parser.add_argument("--proxy", default=None, help="Proxy HTTP estático para el directorio y, con --full, el browser.")
    parser.add_argument(
        "--full",
        action="store_true",
        help="Pagina el directorio con Playwright (un solo browser). Más resultados, más lento.",
    )
    parser.add_argument("--max-pages", type=int, default=3, help="Páginas del directorio por búsqueda cuando se usa --full.")
    parser.add_argument("--summary", default=None, help="Escribe un JSON con los conteos.")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        places = resolve_places(args.ciudad, args.provincia, args.lugar)
    except ValueError as exc:
        parser.error(str(exc))

    out = args.out
    discarded = args.discarded
    if not discarded:
        from pathlib import Path

        discarded = str(Path(out).with_name("descartados.csv"))

    config = RunConfig(
        rubro=args.rubro,
        places=places,
        country=args.country,
        out=out,
        discarded=discarded,
        email_files=args.exclude_emails,
        domain_files=args.exclude_domains,
        csv_files=args.exclude_csv,
        max_leads=args.max_leads,
        max_sites=args.max_sites,
        cache_dir=args.cache_dir,
        proxy_url=args.proxy,
        full=args.full,
        max_pages=args.max_pages,
        summary_path=args.summary,
    )
    try:
        run(config)
    except KeyError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
