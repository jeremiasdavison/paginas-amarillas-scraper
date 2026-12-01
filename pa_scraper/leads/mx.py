"""MX lookup. True only when a DNS MX record exists and is not a null MX.

Failure (timeout, no nameserver) returns None. Callers must not treat None
as deliverable.
"""

import logging

logger = logging.getLogger("pa_scraper.leads")


def lookup_mx(domain: str) -> bool | None:
    domain = (domain or "").strip().lower().rstrip(".")
    if not domain or "." not in domain or " " in domain:
        return False
    try:
        import dns.exception
        import dns.resolver
    except ImportError as exc:
        raise RuntimeError("Falta dnspython. Instalá con: pip install dnspython") from exc

    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5
    try:
        answers = resolver.resolve(domain, "MX")
    except dns.resolver.NXDOMAIN:
        return False
    except dns.resolver.NoAnswer:
        return False
    except (dns.resolver.NoNameservers, dns.exception.Timeout):
        logger.warning("MX no verificable para %s", domain)
        return None
    except dns.exception.DNSException as exc:
        logger.warning("MX falló para %s: %s", domain, exc)
        return None

    for record in answers:
        host = str(record.exchange).strip().rstrip(".").lower()
        if host:
            return True
    return False
