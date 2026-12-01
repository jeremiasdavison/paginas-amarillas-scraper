from dataclasses import dataclass, asdict, fields


COLUMNS = [
    "nombre",
    "rubro",
    "pais",
    "ciudad",
    "web",
    "email",
    "email_fuente",
    "mx_ok",
    "telefono",
    "tamaño_estimado",
    "por_que_encaja",
    "dato_personal",
    "tiene_desarrollo",
    "evidencia_desarrollo",
    "descartado_motivo",
]


@dataclass
class Listing:
    """One directory hit. The directory email is intentionally not stored:
    a lead email has to be read from the company's own site."""

    nombre: str
    website: str | None
    pais: str
    ciudad: str
    provincia: str
    localidad: str
    rubro: str
    keyword: str
    source_url: str
    search_city: str


@dataclass
class FetchedPage:
    url: str
    html: str
    status: int


@dataclass
class CrawlOutcome:
    pages: list[FetchedPage]
    blocked_by_robots: bool = False
    error: str = ""


@dataclass
class Lead:
    nombre: str = ""
    rubro: str = ""
    pais: str = ""
    ciudad: str = ""
    web: str = ""
    email: str = ""
    email_fuente: str = ""
    mx_ok: str = ""
    telefono: str = ""
    tamaño_estimado: str = ""
    por_que_encaja: str = ""
    dato_personal: str = ""
    tiene_desarrollo: str = ""
    evidencia_desarrollo: str = ""
    descartado_motivo: str = ""

    def as_row(self) -> dict:
        row = asdict(self)
        return {key: row[key] for key in COLUMNS}


def empty_lead_from(listing: Listing) -> Lead:
    ciudad = (listing.localidad or "").strip() or f"{listing.ciudad}, {listing.provincia}"
    return Lead(
        nombre=(listing.nombre or "").strip(),
        rubro=listing.rubro,
        pais=listing.pais,
        ciudad=ciudad,
        web=listing.website or "",
    )


# Kept so a future column added on Lead fails the CSV contract loudly in tests.
assert [f.name for f in fields(Lead)] == COLUMNS
