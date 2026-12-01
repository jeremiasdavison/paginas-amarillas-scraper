"""Dedupe against inboxes and domains already contacted or queued.

Matches the email itself and the website's registrable domain (foo.com.ar,
not www or a subdomain). CSV exports are scanned for emails and URLs in
every cell so a new export shape still works.
"""

import csv
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from .domains import normalize_website, registrable_domain, registrable_of_url
from .emails import find_emails

_URL_RE = re.compile(r"https?://[^\s,\"'<>]+", re.I)
_HOST_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$", re.I)


@dataclass
class ExclusionSet:
    emails: set[str] = field(default_factory=set)
    domains: set[str] = field(default_factory=set)

    def blocks_email(self, email: str) -> bool:
        return (email or "").strip().lower() in self.emails

    def blocks_domain(self, domain_or_url: str) -> bool:
        raw = (domain_or_url or "").strip().lower()
        if not raw:
            return False
        if "://" in raw:
            reg = registrable_of_url(raw)
        else:
            reg = registrable_domain(raw.split("/")[0])
        if not reg:
            return False
        return reg in self.domains

    def blocks(self, email: str = "", website: str = "") -> bool:
        if email and self.blocks_email(email):
            return True
        if website and self.blocks_domain(website):
            return True
        if email and "@" in email and self.blocks_domain(email.split("@", 1)[1]):
            return True
        return False


def _add_domain(target: set[str], raw: str) -> None:
    text = (raw or "").strip().lower().strip(".")
    if not text or text.startswith("#"):
        return
    if "@" in text and "://" not in text:
        text = text.split("@", 1)[1]
    website = normalize_website(text) if "://" in text or text.startswith("www.") else None
    host = ""
    if website:
        host = urlparse(website).hostname or ""
    elif _HOST_RE.match(text.split("/")[0]):
        host = text.split("/")[0]
    elif _URL_RE.search(text):
        host = urlparse(_URL_RE.search(text).group(0)).hostname or ""
    reg = registrable_domain(host)
    if reg and "." in reg:
        target.add(reg)


def load_email_file(path: str, into: ExclusionSet) -> None:
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            for email in find_emails(line):
                into.emails.add(email)


def load_domain_file(path: str, into: ExclusionSet) -> None:
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            _add_domain(into.domains, line.strip())


def load_csv_file(path: str, into: ExclusionSet) -> None:
    with open(path, encoding="utf-8", newline="") as handle:
        sample = handle.read(4096)
        handle.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.reader(handle, dialect)
        for row in reader:
            for cell in row:
                for email in find_emails(cell):
                    into.emails.add(email)
                    _add_domain(into.domains, email.split("@", 1)[1])
                for match in _URL_RE.finditer(cell):
                    _add_domain(into.domains, match.group(0))
                _add_domain(into.domains, cell)


def load_exclusions(email_files: list[str], domain_files: list[str], csv_files: list[str]) -> ExclusionSet:
    excluded = ExclusionSet()
    for path in email_files:
        load_email_file(path, excluded)
    for path in domain_files:
        load_domain_file(path, excluded)
    for path in csv_files:
        load_csv_file(path, excluded)
    return excluded
