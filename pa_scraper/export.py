import csv
import json
from .models import Business

# Cell values starting with these trigger formula evaluation in Excel/Sheets/
# LibreOffice. All our fields come from paginasamarillas.com.ar business
# listings, which anyone can register — untrusted input, not just untrusted
# formatting. See CWE-1236 / OWASP "CSV Injection".
_FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value):
    if isinstance(value, str) and value.startswith(_FORMULA_TRIGGERS):
        return "'" + value
    return value


def to_json(businesses: list[Business], path: str):
    with open(path, "w", encoding="utf-8") as f:
        json.dump([b.to_dict() for b in businesses], f, ensure_ascii=False, indent=2)


def to_csv(businesses: list[Business], path: str):
    if not businesses:
        with open(path, "w", encoding="utf-8") as f:
            f.write("")
        return
    fieldnames = list(businesses[0].to_dict().keys())
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for b in businesses:
            row = b.to_dict()
            row = {k: "; ".join(v) if isinstance(v, list) else v for k, v in row.items()}
            row = {k: _csv_safe(v) for k, v in row.items()}
            writer.writerow(row)
