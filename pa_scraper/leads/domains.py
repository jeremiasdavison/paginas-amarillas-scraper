import re
from urllib.parse import urlparse


# Second-level public suffixes we actually meet in LATAM outreach.
# Enough to turn www.foo.com.ar into foo.com.ar without a PSL download.
_MULTI_LABEL_SUFFIXES = {
    "com.ar", "net.ar", "org.ar", "gob.ar", "int.ar", "tur.ar", "mil.ar",
    "com.mx", "org.mx", "gob.mx", "net.mx",
    "com.co", "net.co", "org.co", "gov.co",
    "com.br", "net.br", "org.br", "gov.br",
    "com.pe", "gob.pe", "org.pe", "net.pe",
    "com.uy", "org.uy", "net.uy", "gub.uy",
    "com.cl", "gob.cl", "org.cl",
    "com.ec", "gob.ec", "net.ec",
    "com.py", "gov.py", "org.py",
    "com.bo", "gob.bo", "org.bo",
    "com.ve", "gob.ve", "co.ve",
    "com.do", "gob.do",
    "com.gt", "com.sv", "com.hn", "com.ni", "com.cr", "com.pa",
    "co.uk", "org.uk", "com.au", "com.es", "com.pt",
}

# Hosts that are not the company's own site.
_NOT_OWN_SITE = {
    "facebook.com", "fb.com", "instagram.com", "twitter.com", "x.com",
    "linkedin.com", "linktr.ee", "wa.me", "whatsapp.com", "youtube.com",
    "youtu.be", "tiktok.com", "google.com", "goo.gl", "bit.ly", "t.co",
    "paginasamarillas.com.ar", "paginasamarillas.cl", "paginasamarillas.com.co",
    "mercadolibre.com.ar", "mercadolibre.com", "olx.com.ar", "olx.com",
    "guiaoleo.com.ar", "googleusercontent.com",
}

# Hosted builders the company actually publishes on. These count as their site.
_OWNED_HOST_SUFFIXES = (
    "sites.google.com",
    "negocio.site",
    "wixsite.com",
    "wordpress.com",
    "blogspot.com",
    "my.canva.site",
    "carrd.co",
)


def registrable_domain(host: str) -> str:
    """Registrable domain: foo.com.ar, not www or a subdomain.

    Unknown multi-part suffixes fall back to the last two labels. That is
    conservative for dedupe (it can merge a subdomain with its parent) and
    matches the way the exclusion files are written.
    """
    host = (host or "").strip().lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host:
        return host
    parts = [p for p in host.split(".") if p]
    if parts and parts[0] == "www":
        parts = parts[1:]
    if len(parts) < 2:
        return ".".join(parts)
    last2 = ".".join(parts[-2:])
    if len(parts) >= 3 and last2 in _MULTI_LABEL_SUFFIXES:
        return ".".join(parts[-3:])
    return last2


def host_of(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def registrable_of_url(url: str) -> str:
    return registrable_domain(host_of(url))


def is_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = parsed.hostname or ""
    if not host or host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        return False
    return True


def normalize_website(raw: str | None) -> str | None:
    text = (raw or "").strip()
    if not text:
        return None
    if text.lower().startswith(("mailto:", "javascript:", "tel:")):
        return None
    if text.startswith("//"):
        text = "https:" + text
    if not re.match(r"^https?://", text, re.I):
        text = "http://" + text
    text = text.split("#", 1)[0].strip()
    if not is_http_url(text):
        return None
    return text


def is_own_website(url: str | None) -> bool:
    """False for social profiles, maps and the directory itself."""
    if not url or not is_http_url(url):
        return False
    host = host_of(url)
    if not host:
        return False
    if any(host == suffix or host.endswith("." + suffix) for suffix in _OWNED_HOST_SUFFIXES):
        return True
    reg = registrable_domain(host)
    if reg in _NOT_OWN_SITE or host in _NOT_OWN_SITE:
        return False
    return True


def origin_of(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def public_site_url(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return url
    return f"{parsed.scheme}://{parsed.netloc}/"
