import re
import unicodedata


def _slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"\s+", "-", text)
    return re.sub(r"-+", "-", text).strip("-")


def slugify_location(ciudad: str, provincia: str) -> str:
    """Builds the locality slug paginasamarillas.com.ar expects in its
    /buscar/{locality}/q/{keyword}/ URLs, e.g. ("Neuquén", "Neuquén") -> "neuquen-neuquen",
    ("Ciudad de Buenos Aires", "Buenos Aires") -> "ciudad-de-buenos-aires-buenos-aires".
    """
    return f"{_slug(ciudad)}-{_slug(provincia)}"


def slugify_keyword(rubro: str) -> str:
    return _slug(rubro)
