"""Sources of new filings.

Commission sources come from the commissions' own email notification services
(CPUC Subscription Service and ACC eDocket "Follow a Docket"). The tool reads those
emails from a dedicated inbox over IMAP instead of scraping the docket websites.
Federal Register and press items come from public APIs and RSS feeds.
"""

from dataclasses import dataclass, field


@dataclass
class SourceReport:
    """What one source did on a run. Printed in each digest so gaps are visible."""

    name: str
    ok: bool = True
    found: int = 0
    note: str = ""
    errors: list[str] = field(default_factory=list)
