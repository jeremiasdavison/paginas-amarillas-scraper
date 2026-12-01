"""Dev-team, size and personalization checks against text already fetched.

Facts returned for an email are verbatim sentences from the page. Nothing
here invents a detail that was not on the site.
"""

import re
from dataclasses import dataclass

from .models import FetchedPage
from .textutil import collapse, fold, fold_map, original_window, sentences

# Patterns run on folded (accent-free) text.
_STRONG = [
    r"\bdesarrolladores?\b",
    r"\bdevelopers?\b",
    r"\bprogramadores?\b",
    r"\bsoftware factory\b",
    r"\bfabrica de software\b",
    r"\bingenier[oa]s? de software\b",
    r"\bingenier[oa]s? en sistemas\b",
    r"\banalistas? de sistemas\b",
    r"\bdepartamento de sistemas\b",
    r"\bequipo de sistemas\b",
    r"\bequipo de it\b",
    r"\bequipo it\b",
    r"\bchief technology officer\b",
    r"\bcto\b",
    r"\bnuestro software\b",
    r"\bapp propia\b",
    r"\bplataforma propia\b",
    r"\bdesarrollamos (?:software|apps?|aplicaciones|plataformas|sistemas|productos digitales)\b",
    r"\bdesarrollo de (?:software|apps?|aplicaciones|plataformas|sitios|paginas web)\b",
    r"\bdesarrollo web\b",
    r"\bdesarrollo mobile\b",
    r"\bn8n\b",
    r"\bagencia de ia\b",
    r"\bagencia de inteligencia artificial\b",
    r"\bautomatizacion con ia\b",
    r"\bsoftware a medida\b",
    r"\bsoluciones de software\b",
    r"\baplicaciones? moviles\b",
    r"\bcreamos apps\b",
    r"\bhacemos apps\b",
    r"\bdevops\b",
    r"\bsaas\b",
    r"\bofrecemos inteligencia artificial\b",
    r"\bservicios de inteligencia artificial\b",
    r"\bconsultoria en inteligencia artificial\b",
]
_POSSIBLE = [
    r"\bequipo de tecnologia\b",
    r"\bdepartamento de tecnologia\b",
    r"\barea de sistemas\b",
    r"\bdepartamento de it\b",
    r"\barea de it\b",
    r"\bofrecemos automatizacion\b",
    r"\bservicio de automatizacion\b",
    r"\bservicios de automatizacion\b",
    r"\bimplementamos software\b",
    r"\bsoluciones tecnologicas\b",
    r"\bconsultora tecnologica\b",
    r"\bpartner tecnologico\b",
]
_EXTERNAL_CREDIT = re.compile(
    r"desarrollad[oa] por|disenad[oa] por|hecho por|powered by|creado por|sitio web por"
)
_STRONG_RE = [re.compile(p) for p in _STRONG]
_POSSIBLE_RE = [re.compile(p) for p in _POSSIBLE]

_GIANT_NAME = [re.compile(p) for p in (
    r"\byoung\s*(?:&|and)\s*rubicam\b",
    r"\bogilvy\b",
    r"\bpublicis\b",
    r"\bdentsu\b",
    r"\bleo burnett\b",
    r"\bmccann\b",
    r"\bbbdo\b",
    r"\bhavas\b",
    r"\baccenture\b",
    r"\bandreani\b",
    r"\bkuehne\b",
    r"\bkuhne\b",
    r"\bcorreo argentino\b",
    r"\bdhl\b",
    r"\bfedex\b",
    r"\bups\b",
    r"\boca\b",
    r"\bocasa\b",
    r"\bcruz del sur\b",
    r"\bvia ?cargo\b",
    r"\bmercado ?libre\b",
    r"\bmail boxes\b",
    r"\bswiss medical\b",
    r"\bhospital italiano\b",
    r"\bhospital aleman\b",
    r"\bfavaloro\b",
    r"\bgaleno\b",
    r"\bosde\b",
    r"\bcemic\b",
    r"\bfleni\b",
    r"\bfarmacity\b",
)]

_GIANT_DOMAINS = {
    "andreani.com", "oca.com.ar", "correoargentino.com.ar", "dhl.com",
    "fedex.com", "ups.com", "tnt.com", "mercadolibre.com.ar", "mercadolibre.com",
    "viacargo.com", "viacargo.com.ar", "ocasa.com", "ocasa.com.ar", "yr.com", "ogilvy.com",
    "publicisgroupe.com", "osde.com.ar", "swissmedical.com.ar", "galeno.com.ar",
    "hospitalitaliano.org.ar", "farmacity.com.ar", "farmacity.com",
    "kuehne-nagel.com", "kuehne-nagel.com.ar",
}

_NUM = r"(\d{1,3}(?:[.,]\d{3})+|\d{1,6})"
_SIZE_RES = [
    re.compile(rf"\b{_NUM}\s+empleados\b"),
    re.compile(rf"\b{_NUM}\s+employees\b"),
    re.compile(rf"\b{_NUM}\s+colaboradores\b"),
    re.compile(rf"\bequipo de\s+{_NUM}(?:\s+personas|\s+profesionales)?\b"),
    re.compile(rf"\b{_NUM}\s+personas en (?:el|nuestro) equipo\b"),
    re.compile(rf"\bplantel de\s+{_NUM}\b"),
    re.compile(rf"\bsomos\s+{_NUM}\b(?!\s+anos)"),
]
_BRANCH_RE = re.compile(r"\b(?:mas de\s+)?(\d{1,4})\s+sucursales\b")
_MULTINATIONAL_RE = re.compile(
    r"\bsomos (?:una |un )?(?:empresa |compania )?multinacional\b"
    r"|\bin (?:close to |almost )?\d+ countries\b"
    r"|\ben \d+ paises\b"
)
_FRANCHISE_RE = re.compile(r"\b(?:red de franquicias|sumate como franquiciad\w*|otorgamos franquicias)\b")
_NOT_FRANCHISE_RE = re.compile(r"\b(?:sin franquicia|no somos franquicia|no es una franquicia)\b")

_LEGAL_URL = ("privacy", "privacidad", "politica", "cookies", "terminos", "legal")
_SKIP_SENTENCE = (
    "cookie", "privacidad", "derechos reservados", "javascript",
    "navegador", "todos los derechos", "politica de",
    "agregarlo al carrito", "agregar al carrito", "no tenemos mas stock de este producto",
    "excelente atencion", "nos explico", "super recomendable", "hoy tuvimos",
    "recomiendo", "estatutariamente", "sindicato",
)
_NEWS_WITHOUT_VOICE = (
    "gobierno", "ministro", "salvaguardia", "segun el diario",
    "restringe", "arancel", "boletin oficial",
)
_COMPANY_VOICE = ("somos", "nuestro", "nuestra", "nuestros", "ofrecemos", "contamos", "tenemos")
_PARKED = (
    "domain for sale", "dominio en venta", "buy this domain",
    "this domain is parked", "dominio estacionado",
)


@dataclass(frozen=True)
class DevSignal:
    status: str  # "", "false", "true", "posible"
    evidence: str = ""


@dataclass(frozen=True)
class SizeSignal:
    label: str
    discard_reason: str = ""


def giant_name(nombre: str) -> bool:
    folded = fold(nombre or "")
    return any(pattern.search(folded) for pattern in _GIANT_NAME)


def giant_domain(registrable: str) -> bool:
    return (registrable or "").lower() in _GIANT_DOMAINS


def name_dev_status(nombre: str) -> str | None:
    folded = fold(nombre or "")
    if re.search(r"\bsoftware\b", folded) or re.search(r"\bagencia de ia\b", folded):
        return "true"
    if re.search(r"\bsistemas\b", folded) and not re.search(r"\bsistemas de\b", folded):
        return "posible"
    return None


# Footer credits ("desarrollo web hecho por Estudio X") are not an in-house team.
_CREDIT_PRONE_PREFIXES = ("desarrollo web", "desarrollo de sitios", "desarrollo de paginas")


def _skip_as_credit(folded: str, start: int, end: int, token: str) -> bool:
    window_a = max(0, start - 35)
    window_b = min(len(folded), end + 45)
    window = folded[window_a:window_b]
    credit = _EXTERNAL_CREDIT.search(window)
    if not credit:
        return False
    if any(token.startswith(prefix) for prefix in _CREDIT_PRONE_PREFIXES):
        return True
    credit_start = window_a + credit.start()
    credit_end = window_a + credit.end()
    return credit_start <= start and end <= credit_end


def _search_patterns(text: str, patterns: list[re.Pattern]) -> str:
    folded, indexes = fold_map(text or "")
    for pattern in patterns:
        for match in pattern.finditer(folded):
            if _skip_as_credit(folded, match.start(), match.end(), match.group(0)):
                continue
            window_a = max(0, match.start() - 45)
            window_b = min(len(folded), match.end() + 45)
            return original_window(text, indexes, window_a, window_b)
    return ""


def detect_dev(pages: list[FetchedPage], nombre: str = "") -> DevSignal:
    from .extract import parse_html

    texts = []
    for page in pages:
        text, _, _, _ = parse_html(page.html)
        texts.append((page.url, text))
    by_name = name_dev_status(nombre)
    for url, text in texts:
        evidence = _search_patterns(text, _STRONG_RE)
        if evidence:
            return DevSignal("true", f"En {url}: «{evidence}»")
    if by_name == "true":
        return DevSignal("true", f"El nombre publicado («{nombre}») indica software o IA.")
    for url, text in texts:
        evidence = _search_patterns(text, _POSSIBLE_RE)
        if evidence:
            return DevSignal("posible", f"En {url}: «{evidence}»")
    if by_name == "posible":
        return DevSignal("posible", f"El nombre publicado («{nombre}») menciona sistemas, sin detalle en el sitio.")
    if texts:
        return DevSignal("false", "")
    return DevSignal("", "")


def estimate_size(text: str) -> SizeSignal:
    folded = fold(text or "")
    if any(phrase in folded for phrase in _PARKED):
        return SizeSignal("no publicado", "dominio en venta o estacionado")
    if _MULTINATIONAL_RE.search(folded):
        return SizeSignal("grande", "se describen como multinacional")
    if _FRANCHISE_RE.search(folded) and not _NOT_FRANCHISE_RE.search(folded):
        return SizeSignal("cadena", "red de franquicias")
    branches = [int(n) for n in _BRANCH_RE.findall(folded)]
    if any(n >= 25 for n in branches):
        return SizeSignal(f"cadena ({max(branches)} sucursales, publicado en el sitio)", "cadena con muchas sucursales")
    counts = []
    for pattern in _SIZE_RES:
        for raw in pattern.findall(folded):
            try:
                counts.append(int(str(raw).replace(".", "").replace(",", "")))
            except ValueError:
                continue
    if not counts:
        return SizeSignal("no publicado")
    # Any published headcount of 150+ is a large company. The label for a
    # smaller firm uses the lowest figure the site actually states.
    if any(n >= 150 for n in counts):
        n = max(counts)
        return SizeSignal(f"grande ({n} personas, publicado en el sitio)", "empresa grande")
    n = min(counts)
    if n < 5:
        label = f"micro ({n} personas, publicado en el sitio)"
    elif n <= 50:
        label = f"pyme ({n} personas, publicado en el sitio)"
    else:
        label = f"mediana ({n} personas, publicado en el sitio)"
    return SizeSignal(label)


def off_segment_reason(rubro: str, nombre: str, registrable: str) -> str:
    """A directory hit whose own site is a different kind of business."""
    blob = fold(f"{nombre} {registrable}")
    label = fold(registrable).split(".")[0]
    if rubro == "agencias_marketing":
        if "banco" in label or re.search(r"\bbanco\b", blob):
            return "el sitio es un banco, no una agencia"
        if "vitivinicola" in blob:
            return "institucion sectorial, no una agencia"
    return ""


def _fit_hits(folded: str, terms: tuple[str, ...]) -> int:
    """Whole words only. Plurals count (cargas, campañas). promocional does not count as promocion."""
    hits = 0
    for term in terms:
        token = fold(term)
        if not token:
            continue
        if re.search(rf"\b{re.escape(token)}(?:s|es)?\b", folded):
            hits += 1
    return hits


def _good_sentence(sentence: str) -> bool:
    words = sentence.split()
    if not 8 <= len(words) <= 45:
        return False
    if "@" in sentence:
        return False
    folded = fold(sentence)
    if any(token in folded for token in _SKIP_SENTENCE):
        return False
    letters = sum(ch.isalpha() for ch in sentence)
    return letters >= 20


def _presentable(sentence: str, flat: str) -> str:
    """Drop a leading comma or emoji, but only if what remains is still on the page."""
    raw = collapse(sentence)
    cleaned = re.sub(r"^[^0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", "", raw).strip()
    if cleaned and (cleaned[0].isalpha() or cleaned[0].isdigit()) and cleaned in flat:
        return cleaned
    if raw and (raw[0].isalpha() or raw[0].isdigit()) and raw in flat:
        return raw
    return ""


def _same_fact(left: str, right: str) -> bool:
    def _tokens(value: str) -> set[str]:
        return set(re.findall(r"[a-z0-9]{3,}", fold(value)))

    a, b = _tokens(left), _tokens(right)
    if not a or not b:
        return False
    if a <= b or b <= a:
        return True
    smaller = min(len(a), len(b))
    return len(a & b) / smaller >= 0.72


def _legal_url(url: str) -> bool:
    folded = fold(url or "")
    return any(token in folded for token in _LEGAL_URL)


def personalize(pages: list[FetchedPage], fit_terms: tuple[str, ...]) -> tuple[str, str]:
    """Two quoted sentences that really appear on the site, or empty strings."""
    ranked: list[tuple[int, str, str]] = []
    fallback: list[tuple[str, str]] = []
    for page in pages:
        if _legal_url(page.url):
            continue
        from .extract import parse_html

        text, _, _, _ = parse_html(page.html)
        flat = collapse(text)
        for sentence in sentences(text):
            if not _good_sentence(sentence):
                continue
            shown = _presentable(sentence, flat)
            if not shown:
                continue
            folded = fold(shown)
            if any(token in folded for token in _NEWS_WITHOUT_VOICE) and not any(
                token in folded for token in _COMPANY_VOICE
            ):
                continue
            hits = _fit_hits(folded, fit_terms)
            if hits <= 0:
                if re.search(r"\d", shown):
                    fallback.append((shown, page.url))
                continue
            score = hits + (1 if re.search(r"\d", shown) else 0)
            ranked.append((score, shown, page.url))
    ranked.sort(key=lambda item: (-item[0], abs(len(item[1]) - 140)))
    used: set[str] = set()
    por_que = ""
    dato = ""
    por_que_sentence = ""

    def _quote(url: str, sentence: str) -> str:
        return f"En {url}: «{sentence}»"

    for _score, sentence, url in ranked:
        if sentence in used or (por_que_sentence and _same_fact(sentence, por_que_sentence)):
            continue
        if not por_que:
            por_que = _quote(url, sentence)
            por_que_sentence = sentence
            used.add(sentence)
            continue
        dato = _quote(url, sentence)
        break
    if por_que and not dato:
        for sentence, url in fallback:
            if sentence in used or _same_fact(sentence, por_que_sentence):
                continue
            dato = _quote(url, sentence)
            break
    return por_que, dato
