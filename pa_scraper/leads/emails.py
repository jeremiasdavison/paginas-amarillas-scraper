"""Company inboxes published verbatim on the company's own site.

Personal mailboxes (a person's name, on the company domain or on Gmail)
are rejected. Addresses are never guessed or completed from a pattern.
"""

import re

from .domains import registrable_domain
from .textutil import fold

# A mailbox we can write to as the company, not as a person.
ROLES = {
    "info", "hola", "hello", "hi", "contacto", "contact", "contactenos",
    "ventas", "venta", "sales", "comercial", "comercial1", "administracion",
    "admin", "adm", "operaciones", "operacion", "oficina", "consultas",
    "consulta", "reservas", "reserva", "turnos", "turno", "recepcion",
    "atencion", "atencionalcliente", "soporte", "support", "pedidos",
    "pedido", "compras", "compra", "facturacion", "rrhh", "prensa",
    "marketing", "gerencia", "direccion", "clientes", "billing",
    "logistica", "deposito", "almacen", "envios", "envio", "cotizaciones",
    "cotizacion", "presupuestos", "presupuesto", "comunicacion", "proyectos",
    "agencia", "equipo", "correo", "general", "central", "sucursal",
    "mayorista", "mayoristas", "distribucion", "clinica", "secretaria",
    "asistencia", "help", "helpdesk", "servicio", "servicios", "accounts",
    "accounting", "finance", "finanzas", "tesoreria", "cobranzas", "cobros",
    "pagos", "calidad", "empleo", "trabajo", "postventa", "posventa",
    "repuestos", "flota", "trafico", "despacho", "despachos", "warehouse",
    "shipping", "exportacion", "importacion", "comercio", "comex",
    "preventa", "publicidad", "eventos", "studio", "estudio", "cuentas",
    "medios", "produccion", "taller", "laboratorio", "admision",
    "admisiones", "coordinacion", "mesadeentradas", "recepcion",
    "consultorios", "turnero", "pacientes", "obrasociales",
}

GENERIC_TOKENS = {
    "norte", "sur", "este", "oeste", "caba", "bsas", "rosario", "cordoba",
    "mendoza", "web", "online", "ar", "argentina", "grupo", "pyme", "pymes",
    "shop", "store", "oficial", "mail", "email", "ok", "ba", "lp", "mdq",
    "centro", "suc", "arg", "latam", "srl", "sa",
}

FREEMAIL = {
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.com.ar",
    "outlook.com", "outlook.es", "live.com", "live.com.ar", "yahoo.com",
    "yahoo.com.ar", "yahoo.es", "icloud.com", "me.com", "proton.me",
    "protonmail.com", "gmx.com", "aol.com", "fibertel.com.ar",
    "speedy.com.ar", "arnet.com.ar", "ciudad.com.ar", "uol.com.ar",
    "msn.com",
}

JUNK_DOMAINS = {
    "example.com", "example.org", "example.net", "sentry.io", "wixpress.com",
    "schema.org", "w3.org", "googleapis.com", "cloudflare.com", "jquery.com",
    "mysite.com", "email.com", "domain.com", "tudominio.com", "tuemail.com",
    "mailinator.com", "guerrillamail.com", "tempmail.com", "yopmail.com",
    "sentry-next.wixpress.com", "github.com", "wordpress.org", "wix.com",
    "godaddy.com", "squarespace.com", "shopify.com", "ionos.com",
    "paginasamarillas.com.ar",
}

JUNK_LOCAL = {
    "noreply", "no-reply", "donotreply", "do-not-reply", "mailer-daemon",
    "postmaster",
}

_BAD_TLDS = {"png", "jpg", "jpeg", "gif", "webp", "svg", "css", "js", "woff", "ttf", "map"}

# Common given names in Argentina and the ones that show up as personal
# inboxes. Used only to reject a mailbox, never to look a person up.
FIRST_NAMES = {
    "juan", "maria", "jose", "carlos", "ana", "laura", "diego", "martin",
    "marcelo", "rodrigo", "gonzalo", "fernando", "pablo", "andres", "andrea",
    "luciana", "florencia", "sofia", "valeria", "natalia", "carolina",
    "daniel", "alejandro", "gabriela", "silvia", "roberto", "sergio",
    "ricardo", "eduardo", "mario", "jorge", "luis", "pedro", "miguel",
    "ramon", "oscar", "raul", "hector", "hugo", "ruben", "claudia",
    "patricia", "veronica", "silvana", "mariana", "cecilia", "paula",
    "adriana", "graciela", "monica", "elena", "estela", "beatriz", "norma", "susana",
    "marta", "rosa", "lucia", "julia", "camila", "agustina", "nicolas",
    "facundo", "emiliano", "santiago", "matias", "lucas", "tomas",
    "benjamin", "ignacio", "francisco", "manuel", "hernan", "leandro",
    "ezequiel", "gustavo", "alberto", "enrique", "armando", "cesar",
    "claudio", "damian", "dario", "esteban", "fabian", "federico", "german",
    "guillermo", "horacio", "ivan", "javier", "leonardo", "marcos",
    "mauricio", "nestor", "norberto", "orlando", "osvaldo", "rafael",
    "ramiro", "sebastian", "victor", "walter", "cristian", "christian",
    "gaston", "eugenia", "romina", "vanina", "yanina", "noelia", "daniela",
    "fernanda", "lorena", "silvina", "viviana", "alejandra", "constanza",
    "pilar", "ines", "irene", "isabel", "mercedes", "olga", "raquel",
    "teresa", "virginia", "ximena", "yamila", "brenda", "carla", "debora",
    "eliana", "ivana", "jesica", "jessica", "karen", "liliana", "magali",
    "nadia", "rocio", "tamara", "ulises", "vicente", "yamil", "john",
    "michael", "david", "james", "robert", "peter", "alex", "chris",
    "mike", "steve", "mark", "paul", "anna", "emma", "sarah", "jennifer",
    "agustin", "bruno", "catalina", "dolores", "emilia", "felipe", "hugo",
    "joaquin", "karina", "leticia", "mariano", "nadia", "octavio", "pia",
    "rocio", "soledad", "tomas", "valentina", "ximena",
}

_EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+\-])"
    r"([A-Za-z0-9][A-Za-z0-9._%+\-]{0,63})"
    r"@"
    r"([A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)+)"
)


def find_emails(blob: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for match in _EMAIL_RE.finditer(blob or ""):
        email = f"{match.group(1)}@{match.group(2)}".lower()
        if email in seen:
            continue
        if _structurally_ok(email):
            seen.add(email)
            found.append(email)
    return found


def _structurally_ok(email: str) -> bool:
    local, domain = email.split("@", 1)
    if local in JUNK_LOCAL or local.endswith("."):
        return False
    tld = domain.rsplit(".", 1)[-1]
    if tld in _BAD_TLDS or len(tld) < 2:
        return False
    if registrable_domain(domain) in JUNK_DOMAINS or domain in JUNK_DOMAINS:
        return False
    return True


def _parts(local: str) -> list[str]:
    base = re.sub(r"\d+$", "", local.strip().lower())
    return [p for p in re.split(r"[._\-]+", base) if p]


def is_role_local(local: str) -> bool:
    parts = _parts(local)
    if not parts:
        return False
    if len(parts) == 1 and parts[0] in ROLES:
        return True
    if any(p in ROLES for p in parts) and all(p in ROLES or p in GENERIC_TOKENS for p in parts):
        return True
    return False


def is_personal_local(local: str) -> bool:
    """A person's mailbox. Role addresses are never personal, even if a
    token coincides with a name (none of the role words are given names)."""
    if is_role_local(local):
        return False
    flat_local = re.sub(r"[^a-z]", "", re.sub(r"\d+", "", local))
    if flat_local.startswith(("dra", "dr", "lic", "prof")) and not any(
        bit in flat_local for bit in ("distribuid", "clinic", "laborator", "veterinar", "transport", "logistic")
    ):
        return True
    parts = _parts(local)
    if not parts:
        return False
    if any(part in FIRST_NAMES for part in parts):
        return True
    if len(parts) >= 2 and all(part.isalpha() and len(part) >= 3 for part in parts[:2]):
        # nombre.apellido style, even when the given name is uncommon.
        if not any(part in GENERIC_TOKENS or part in ROLES for part in parts):
            return True
    # estelatarditi@ / hectorgui28@ — a given name glued to a surname.
    # Company words in the same mailbox (distribuidoraalberto) stay.
    flat = re.sub(r"[^a-z]", "", re.sub(r"\d+", "", local))
    business_bits = (
        "distribuid", "logistic", "flete", "clinic", "laborator", "transport",
        "mayorist", "importad", "deposito", "servicio", "consultor",
    )
    if any(bit in flat for bit in business_bits):
        return False
    for name in FIRST_NAMES:
        if len(name) >= 5 and flat.startswith(name) and len(flat) >= len(name) + 3:
            return True
    return False


def _tokens(*blobs: str) -> set[str]:
    out: set[str] = set()
    for blob in blobs:
        for raw in re.split(r"[^a-z0-9]+", fold(blob)):
            if len(raw) >= 4 and raw not in GENERIC_TOKENS and raw not in {"para", "como", "esta", "este", "srl"}:
                out.add(raw)
    return out


def shares_identity(email_domain: str, site_domain: str, company_name: str) -> bool:
    email_reg = registrable_domain(email_domain)
    site_reg = registrable_domain(site_domain)
    if email_reg and email_reg == site_reg:
        return True
    email_tokens = _tokens(email_reg.split(".")[0] if email_reg else "")
    other = _tokens(site_reg.split(".")[0] if site_reg else "", company_name)
    return bool(email_tokens & other)


def classify_email(email: str, site_domain: str, company_name: str) -> str:
    """Return accept, personal, unrelated or junk."""
    email = (email or "").strip().lower()
    if not _structurally_ok(email) or email.count("@") != 1:
        return "junk"
    local, domain = email.split("@", 1)
    if is_personal_local(local):
        return "personal"
    related = shares_identity(domain, site_domain, company_name)
    freemail = registrable_domain(domain) in FREEMAIL or domain in FREEMAIL
    if freemail and _named_practitioner(company_name, local):
        return "personal"
    companyish = _local_is_companyish(local, company_name, site_domain)
    # A surname on the company domain (drosman@) is still a person.
    # Role inboxes and addresses that spell the company name are not.
    if companyish and (related or freemail):
        return "accept"
    if freemail or related:
        return "personal"
    return "unrelated"


def _named_practitioner(company_name: str, local: str) -> bool:
    """A solo practice that publishes the doctor's own freemail."""
    if is_role_local(local):
        return False
    if re.match(r"^(dr|dra|doctor|doctora)\b", fold(company_name or "")):
        return True
    flat = re.sub(r"[^a-z]", "", re.sub(r"\d+", "", local))
    return flat.startswith(("dra", "dr", "lic"))


def _local_is_companyish(local: str, company_name: str, site_domain: str) -> bool:
    if is_role_local(local):
        return True
    parts = _parts(local)
    if parts and all(part in GENERIC_TOKENS or part in ROLES for part in parts):
        return True
    local_flat = re.sub(r"[^a-z0-9]", "", local)
    return any(token in local_flat for token in _tokens(company_name, site_domain) if len(token) >= 5)


def rank_email(email: str, site_domain: str, company_name: str) -> int | None:
    kind = classify_email(email, site_domain, company_name)
    if kind != "accept":
        return None
    local, domain = email.split("@", 1)
    score = 0
    if registrable_domain(domain) == registrable_domain(site_domain):
        score += 50
    if is_role_local(local):
        score += 30
    if _parts(local)[:1] and _parts(local)[0] in {"info", "hola", "contacto", "ventas", "comercial", "operaciones"}:
        score += 10
    if registrable_domain(domain) in FREEMAIL:
        score -= 5
    return score
