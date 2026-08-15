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


def _format_opening_hours(opening_hours: list[dict]) -> str | None:
    """Flattens the site's per-day hours structure into one readable string,
    e.g. "Lunes 07:00-01:00; Martes 07:00-01:00; ...". Kept as a single string
    so it survives a CSV round-trip without needing a nested column."""
    if not opening_hours:
        return None
    parts = []
    for day in opening_hours:
        name = day.get("dayName")
        if not name:
            continue
        if day.get("is24Hours"):
            parts.append(f"{name} 24hs")
            continue
        ranges = [
            f"{oh.get('openingHour')}-{oh.get('closingHour')}"
            for oh in (day.get("operationHours") or [])
            if oh.get("openingHour") and oh.get("closingHour")
        ]
        parts.append(f"{name} {', '.join(ranges)}" if ranges else f"{name} cerrado")
    return "; ".join(parts) if parts else None


def _parse_common(item: dict) -> dict:
    """Fields shared between a search-result item and a profile-page payload —
    both use the same business shape."""
    main_address = item.get("mainAddress") or {}
    all_phones = main_address.get("allPhones") or main_address.get("allPhonesList") or []
    phones = [p.get("phoneToShow") or p.get("number") for p in all_phones if p]
    contact_map = item.get("contactMap") or {}

    def _first(channel):
        return (contact_map.get(channel) or [None])[0]

    emails = item.get("emails") or []
    photos = [img.get("src") for img in (item.get("imagenes") or []) if img.get("src")]

    return dict(
        id=str(item.get("id", "")),
        name=item.get("name", ""),
        phones=[p for p in phones if p],
        whatsapp=_first("WHATSAPP"),
        email=emails[0] if emails else None,
        website=_first("WEB"),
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
        description=item.get("infoEmpresa") or item.get("infoLine") or None,
        slogan=item.get("slogan") or None,
        logo_url=item.get("logoUrl") or None,
        photos=photos,
        facebook=_first("FACEBOOK"),
        instagram=_first("INSTAGRAM"),
        tiktok=_first("TIKTOK"),
        google_maps=_first("GMB"),
    )


def parse_results(page_props: dict, search_term: str = "", search_location: str = "") -> list[Business]:
    businesses = []
    for item in page_props.get("results") or []:
        businesses.append(
            Business(
                **_parse_common(item),
                category=search_term,
                search_term=search_term,
                search_location=search_location,
            )
        )
    return businesses


def parse_profile_details(html: str) -> dict | None:
    """Extracts the fields that only exist on an individual business profile
    page (/fichas/...): opening hours, rating, a featured review, keywords and
    videos. Search-result payloads carry none of these — `openingHours` is
    present but always empty there — so this needs its own request per
    business. Returns None if the page has no usable payload.

    Note: the top-level `rating` field is always null on this site; the real
    score lives in `reviews.rating`, which is 0 when nobody has reviewed."""
    data = extract_next_data(html)
    if not data:
        return None
    payload = (data.get("props", {}).get("pageProps", {}) or {}).get("data")
    if not payload:
        return None

    reviews = payload.get("reviews") or {}
    rating = reviews.get("rating") or None
    comment = (reviews.get("comments") or "").strip() or None

    return {
        "opening_hours": _format_opening_hours(payload.get("openingHours") or []),
        "rating": round(rating, 2) if isinstance(rating, (int, float)) and rating else None,
        "review": comment,
        "keywords": [k for k in (payload.get("listKeywords") or []) if k],
        "videos": [v for v in (payload.get("videos") or []) if isinstance(v, str)],
    }
