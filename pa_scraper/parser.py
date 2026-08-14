import json
import re
from .models import Business

_NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S
)


def extract_next_data(html: str) -> dict | None:
    """Pulls the server-rendered __NEXT_DATA__ JSON blob out of a
    paginasamarillas.com.ar page. Returns None if not present (e.g. blocked,
    404, or the page layout changed)."""
    match = _NEXT_DATA_RE.search(html)
    if not match:
        return None
    return json.loads(match.group(1))


def parse_results(page_props: dict, search_term: str = "", search_location: str = "") -> list[Business]:
    businesses = []
    for item in page_props.get("results") or []:
        main_address = item.get("mainAddress") or {}
        all_phones = main_address.get("allPhones") or []
        phones = [p.get("phoneToShow") or p.get("number") for p in all_phones if p]
        contact_map = item.get("contactMap") or {}
        whatsapp = (contact_map.get("WHATSAPP") or [None])[0]
        website = (contact_map.get("WEB") or [None])[0]
        emails = item.get("emails") or []

        businesses.append(
            Business(
                id=str(item.get("id", "")),
                name=item.get("name", ""),
                category=search_term,
                phones=[p for p in phones if p],
                whatsapp=whatsapp,
                email=emails[0] if emails else None,
                website=website,
                street=main_address.get("streetName"),
                street_number=main_address.get("streetNumber"),
                locality=main_address.get("localityToShow"),
                latitude=main_address.get("latitude"),
                longitude=main_address.get("longitude"),
                profile_url=(
                    f"https://www.paginasamarillas.com.ar{item['infoUrl']}"
                    if item.get("infoUrl")
                    else None
                ),
                search_term=search_term,
                search_location=search_location,
            )
        )
    return businesses
