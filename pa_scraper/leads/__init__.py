"""Lead pipeline on top of the Páginas Amarillas scraper.

Searches a directory, visits each company's own website, and keeps a lead
only when a generic company inbox is published verbatim on that site, the
domain has MX records, and the company does not already sell software or
staff a development team.

Adding another country means a new SearchDirectory registered in
``directories.py``. The qualification rules (email, MX, dev-team, dedupe)
stay the same.
"""

from .pipeline import run
from .models import COLUMNS, Lead

__all__ = ["run", "COLUMNS", "Lead"]
