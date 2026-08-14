import csv
import json
from .models import Business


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
            row["phones"] = "; ".join(row["phones"])
            writer.writerow(row)
