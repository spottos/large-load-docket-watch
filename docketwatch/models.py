"""Core data types."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class KeyDate:
    date: str  # ISO date, YYYY-MM-DD
    event: str


@dataclass
class Filing:
    """One document or press item tied to a watched docket."""

    commission: str              # ACC, CPUC, FERC
    docket_id: str               # canonical id from config, e.g. A.24-11-007
    title: str
    url: str
    source: str                  # cpuc_fpss, acc_email, federal_register, news, manual
    filed_date: str = ""         # ISO date the commission lists
    doc_type: str = ""           # Ruling, Comments, Proposed Decision...
    filed_by: str = ""
    outlet: str = ""             # press items only
    first_seen: str = ""         # ISO date this tool first saw it
    excerpt: str = ""            # source-provided abstract, if any (fed to the summarizer)
    # Filled by the summarizer
    what_it_says: str = ""
    why_it_matters: str = ""
    materiality: str = ""        # high, medium, low
    key_dates: list[KeyDate] = field(default_factory=list)
    uid: str = ""

    def __post_init__(self) -> None:
        if not self.uid:
            self.uid = make_uid(self.url, self.docket_id, self.title, self.filed_date)
        self.key_dates = [k if isinstance(k, KeyDate) else KeyDate(**k) for k in self.key_dates]

    @property
    def is_press(self) -> bool:
        return self.source == "news"

    @property
    def is_summarized(self) -> bool:
        return bool(self.what_it_says)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Filing":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})


def make_uid(url: str, docket_id: str, title: str, filed_date: str) -> str:
    """Stable id. Prefer the document URL; fall back to docket + title + date."""
    basis = url.split("?")[0].strip().lower() if url else f"{docket_id}|{title}|{filed_date}".lower()
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]
