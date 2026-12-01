"""Pull visible text, literal emails and public phones out of one HTML page.

An email counts only when it is contiguous inside a single text node or a
mailto: href. Obfuscation (info [at] dominio) is ignored on purpose.
"""

import re
from urllib.parse import unquote

from bs4 import BeautifulSoup, Comment

from .emails import find_emails
from .textutil import collapse, fold

_SKIP_TAGS = {"script", "style", "noscript", "template", "svg"}
_PHONE_HINTS = ("telefono", "tel.", "tel:", "celular", "whatsapp", "llamanos", "llame", "+54")
_PHONE_RE = re.compile(r"(\+?\d[\d\s().\-]{6,18}\d)")


def parse_html(html: str) -> tuple[str, list[tuple[str, str]], list[str], list[str]]:
    """Return (visible text, anchors, literal emails, phone strings)."""
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup.find_all(_SKIP_TAGS):
        tag.decompose()

    anchors: list[tuple[str, str]] = []
    mailto_blobs: list[str] = []
    tel_blobs: list[str] = []
    for tag in soup.find_all("a"):
        href = tag.get("href") or ""
        label = tag.get_text(" ", strip=True)
        lower = href.strip().lower()
        if lower.startswith("mailto:"):
            mailto_blobs.append(unquote(href))
        elif lower.startswith("tel:"):
            tel_blobs.append(unquote(href.split("?", 1)[0]))
        elif href and not lower.startswith(("javascript:", "#")):
            anchors.append((label, href))

    emails: list[str] = []
    seen: set[str] = set()

    def _add(blob: str) -> None:
        for email in find_emails(blob):
            if email not in seen:
                seen.add(email)
                emails.append(email)

    for blob in mailto_blobs:
        _add(blob)
    for node in soup.find_all(string=True):
        if isinstance(node, Comment):
            continue
        parent = getattr(node, "parent", None)
        if parent is not None and getattr(parent, "name", None) in _SKIP_TAGS:
            continue
        _add(str(node))

    extras: list[str] = []
    description = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if description and description.get("content"):
        extras.append(str(description["content"]))
    # alt/aria can hold an email, but the caption of a photo is not a fact
    # we can quote in an email. Emails are kept; the caption is not.
    for tag in soup.find_all(True):
        for attr in ("alt", "aria-label"):
            value = tag.get(attr)
            if isinstance(value, str) and "@" in value:
                _add(value)

    text = soup.get_text("\n", strip=True)
    if extras:
        text = text + "\n" + "\n".join(extras)
    phones = _phones(text, tel_blobs)
    return text, anchors, emails, phones


def _placeholder_phone(digits: str) -> bool:
    """Demo numbers that show up in Wix/template themes, not a published line."""
    tail = digits[-8:] if len(digits) >= 8 else digits
    if len(set(tail)) <= 1:
        return True
    if tail in {"12345678", "12345679", "87654321", "12341234", "01234567"}:
        return True
    return "12345678" in digits or "1234567" in digits[-8:]


def _plausible_phone(raw: str) -> bool:
    digits = re.sub(r"\D", "", raw or "")
    if not 8 <= len(digits) <= 15:
        return False
    # Years and short ids.
    if re.fullmatch(r"20\d{2}", digits):
        return False
    if _placeholder_phone(digits):
        return False
    return True


def _phones(text: str, tel_hrefs: list[str]) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()

    def _push(raw: str) -> None:
        cleaned = collapse(raw).strip()
        key = re.sub(r"\D", "", cleaned)
        if key.startswith("00"):
            key = key[2:]
        if not _plausible_phone(cleaned) or key in seen:
            return
        seen.add(key)
        found.append(cleaned)

    for href in tel_hrefs:
        raw = href.split(":", 1)[-1]
        _push(raw)
    for line in (text or "").splitlines():
        folded = fold(line)
        if not any(hint in folded for hint in _PHONE_HINTS):
            continue
        for match in _PHONE_RE.finditer(line):
            _push(match.group(1))
    return found
