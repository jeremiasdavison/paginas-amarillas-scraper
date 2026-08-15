from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Business:
    id: str
    name: str
    category: str = ""
    phones: list[str] = field(default_factory=list)
    whatsapp: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    street: Optional[str] = None
    street_number: Optional[str] = None
    locality: Optional[str] = None
    latitude: Optional[str] = None
    longitude: Optional[str] = None
    profile_url: Optional[str] = None

    # Present in search results, no extra request needed.
    description: Optional[str] = None
    slogan: Optional[str] = None
    logo_url: Optional[str] = None
    photos: list[str] = field(default_factory=list)
    facebook: Optional[str] = None
    instagram: Optional[str] = None
    tiktok: Optional[str] = None
    google_maps: Optional[str] = None

    # Only present on the individual profile page — populated when the
    # scraper runs with details enabled (one extra request per business).
    opening_hours: Optional[str] = None
    rating: Optional[float] = None
    review: Optional[str] = None
    keywords: list[str] = field(default_factory=list)
    videos: list[str] = field(default_factory=list)

    search_term: str = ""
    search_location: str = ""

    def to_dict(self) -> dict:
        return asdict(self)
