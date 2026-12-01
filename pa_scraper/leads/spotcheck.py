"""Refetch email_fuente and confirm the inbox is really on that page.

Usage:
    python -m pa_scraper.leads.spotcheck --csv leads.csv --per-rubro 10
"""

import argparse
import csv
import logging
import random
import re
import time

import requests

from .crawl import HEADERS
from .extract import parse_html

logger = logging.getLogger("pa_scraper.leads.spotcheck")


_SCRIPT_STYLE = re.compile(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1>")


def email_published(html: str, email: str) -> str:
    """Return raw, visible or missing.

    raw: the address is contiguous in the HTML outside script/style.
    visible: a text node or mailto: has it, but the source splits or encodes it.
    missing: neither. An address that only exists inside a <script> is missing.
    """
    needle = (email or "").strip().lower()
    if not needle or "@" not in needle:
        return "missing"
    stripped = _SCRIPT_STYLE.sub(" ", html or "")
    in_source = needle in stripped.lower()
    _text, _anchors, emails, _phones = parse_html(html or "")
    in_text = needle in emails
    if in_source:
        return "raw"
    if in_text:
        return "visible"
    return "missing"


def check_rows(rows: list[dict], per_rubro: int, sleeper=time.sleep, session: requests.Session | None = None) -> list[dict]:
    session = session or requests.Session()
    picked: list[dict] = []
    counts: dict[str, int] = {}
    for row in rows:
        if (row.get("descartado_motivo") or "").strip():
            continue
        if not (row.get("email") or "").strip():
            continue
        rubro = row.get("rubro") or ""
        if counts.get(rubro, 0) >= per_rubro:
            continue
        counts[rubro] = counts.get(rubro, 0) + 1
        picked.append(row)

    report = []
    for index, row in enumerate(picked, 1):
        url = (row.get("email_fuente") or "").strip()
        email = (row.get("email") or "").strip()
        result = "missing"
        status = 0
        error = ""
        if url:
            try:
                response = session.get(url, headers=HEADERS, timeout=(4, 12), allow_redirects=True)
                status = response.status_code
                result = email_published(response.text, email) if status < 400 else "missing"
                if status >= 400:
                    error = f"http {status}"
            except requests.RequestException as exc:
                error = type(exc).__name__
                result = "missing"
        report.append(
            {
                "rubro": row.get("rubro") or "",
                "nombre": row.get("nombre") or "",
                "email": email,
                "email_fuente": url,
                "status": status,
                "resultado": result,
                "error": error,
            }
        )
        logger.info("[%d/%d] %s %s → %s", index, len(picked), row.get("nombre"), email, result)
        if index < len(picked):
            sleeper(random.uniform(0.8, 1.6))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vuelve a bajar email_fuente y confirma que el email está en la página.")
    parser.add_argument("--csv", required=True)
    parser.add_argument("--per-rubro", type=int, default=10)
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    with open(args.csv, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    report = check_rows(rows, args.per_rubro)
    ok = sum(1 for item in report if item["resultado"] in {"raw", "visible"})
    print(f"confirmados {ok}/{len(report)}")
    for item in report:
        print(f"{item['resultado']:8} {item['rubro']:22} {item['nombre'][:40]:40} {item['email']}")
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["rubro", "nombre", "email", "email_fuente", "status", "resultado", "error"])
            writer.writeheader()
            writer.writerows(report)
    return 0 if report and ok == len(report) else 1


if __name__ == "__main__":
    raise SystemExit(main())
