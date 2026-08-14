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
    search_term: str = ""
    search_location: str = ""

    def to_dict(self) -> dict:
        return asdict(self)
