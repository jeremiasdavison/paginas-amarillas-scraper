"""Decide whether one directory listing becomes a lead.

The email is taken only from pages fetched from the company's own site.
"""

from .dedupe import ExclusionSet
from .domains import public_site_url, registrable_of_url
from .emails import classify_email, rank_email
from .extract import parse_html
from .models import CrawlOutcome, Lead, Listing, empty_lead_from
from .qualify import detect_dev, estimate_size, giant_domain, giant_name, off_segment_reason, personalize
from .segments import Segment

MOTIVO_SIN_SITIO = "sin sitio web propio"
MOTIVO_GRANDE = "empresa grande o multinacional"
MOTIVO_YA = "ya contactada o en cola"
MOTIVO_ROBOTS = "robots.txt no permite la lectura"
MOTIVO_CAIDO = "sitio inaccesible"
MOTIVO_SIN_EMAIL = "sin email literal en el sitio"
MOTIVO_PERSONAL = "solo hay emails personales"
MOTIVO_TERCERO = "el email publicado no es del dominio de la empresa"
MOTIVO_MX = "el dominio del email no tiene MX"
MOTIVO_MX_DUDOSO = "no se pudo verificar el MX"
MOTIVO_DEV = "tienen equipo de desarrollo o venden software/IA"
MOTIVO_POSIBLE = "evidencia ambigua de equipo tecnico"
MOTIVO_CADENA = "franquicia o cadena grande"
MOTIVO_PARKED = "dominio en venta o estacionado"
MOTIVO_SIN_HECHO = "sin un hecho verificable en el sitio para personalizar"
MOTIVO_DUP = "duplicado en esta corrida"


def evaluate_listing(
    listing: Listing,
    outcome: CrawlOutcome | None,
    segment: Segment,
    exclusion: ExclusionSet,
    mx_lookup,
) -> Lead:
    lead = empty_lead_from(listing)
    website = listing.website or ""
    if not website:
        lead.descartado_motivo = MOTIVO_SIN_SITIO
        return lead

    site_reg = registrable_of_url(website)
    if giant_name(listing.nombre) or giant_domain(site_reg):
        lead.descartado_motivo = MOTIVO_GRANDE
        dev = detect_dev([], listing.nombre)
        lead.tiene_desarrollo = dev.status
        lead.evidencia_desarrollo = dev.evidence
        return lead
    if exclusion.blocks_domain(website):
        lead.descartado_motivo = MOTIVO_YA
        return lead

    outcome = outcome or CrawlOutcome([])
    if outcome.blocked_by_robots and not outcome.pages:
        lead.descartado_motivo = MOTIVO_ROBOTS
        return lead
    if not outcome.pages:
        lead.descartado_motivo = MOTIVO_CAIDO
        return lead

    final_url = outcome.pages[0].url or website
    final_reg = registrable_of_url(final_url) or site_reg
    lead.web = public_site_url(final_url)

    if exclusion.blocks_domain(lead.web) or giant_domain(final_reg):
        lead.descartado_motivo = MOTIVO_YA if exclusion.blocks_domain(lead.web) else MOTIVO_GRANDE
        return lead

    parsed = [parse_html(page.html) for page in outcome.pages]
    combined = "\n".join(text for text, _, _, _ in parsed)

    best: tuple[int, str, str] | None = None
    kinds: set[str] = set()
    phones: list[str] = []
    for page, (text, _anchors, emails, page_phones) in zip(outcome.pages, parsed):
        phones.extend(page_phones)
        for email in emails:
            kind = classify_email(email, final_reg, listing.nombre)
            kinds.add(kind)
            score = rank_email(email, final_reg, listing.nombre)
            if score is None:
                continue
            if best is None or score > best[0]:
                best = (score, email, page.url)

    dev = detect_dev(outcome.pages, listing.nombre)
    lead.tiene_desarrollo = dev.status or "false"
    lead.evidencia_desarrollo = dev.evidence

    if best is None:
        if "personal" in kinds and "accept" not in kinds:
            lead.descartado_motivo = MOTIVO_PERSONAL
        elif "unrelated" in kinds:
            lead.descartado_motivo = MOTIVO_TERCERO
        else:
            lead.descartado_motivo = MOTIVO_SIN_EMAIL
        return lead

    _score, email, source = best
    lead.email = email
    lead.email_fuente = source
    if exclusion.blocks(email=email, website=lead.web):
        lead.descartado_motivo = MOTIVO_YA
        return lead

    mx = mx_lookup(email.split("@", 1)[1])
    if mx is True:
        lead.mx_ok = "true"
    elif mx is False:
        lead.mx_ok = "false"
        lead.descartado_motivo = MOTIVO_MX
        return lead
    else:
        lead.mx_ok = ""
        lead.descartado_motivo = MOTIVO_MX_DUDOSO
        return lead

    if dev.status == "true":
        lead.descartado_motivo = MOTIVO_DEV
        return lead
    if dev.status == "posible":
        lead.descartado_motivo = MOTIVO_POSIBLE
        return lead

    size = estimate_size(combined)
    lead.tamaño_estimado = size.label
    if size.discard_reason == "dominio en venta o estacionado":
        lead.descartado_motivo = MOTIVO_PARKED
        return lead
    if size.discard_reason:
        lead.descartado_motivo = MOTIVO_CADENA if "franquicia" in size.discard_reason or "cadena" in size.discard_reason or "sucursales" in size.discard_reason else MOTIVO_GRANDE
        return lead

    mismatch = off_segment_reason(segment.rubro, listing.nombre, final_reg)
    if mismatch:
        lead.descartado_motivo = mismatch
        return lead

    por_que, dato = personalize(outcome.pages, segment.fit_terms)
    if not por_que:
        lead.descartado_motivo = MOTIVO_SIN_HECHO
        return lead
    lead.por_que_encaja = por_que
    lead.dato_personal = dato
    lead.telefono = phones[0] if phones else ""
    lead.descartado_motivo = ""
    return lead
