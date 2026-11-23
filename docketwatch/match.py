"""Find watched docket numbers inside free text (email bodies, titles, headlines)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:
    from .config import Docket

# ACC: E-01345A-25-0105, E-00000A-25-0069 (utility type letter, company code, year, matter)
ACC_RE = re.compile(r"\b[A-Z]{1,2}-\d{5}[A-Z]-\d{2}-\d{4}\b")
# CPUC: A.24-11-007, R.26-04-009, A2411007, I.23-01-002, C.25-03-001
CPUC_RE = re.compile(r"\b([ARICP])\.?\s?(\d{2})-?(\d{2})-?(\d{3})\b")
# FERC: RM26-4-000, EL26-71-000, ER27-532-000
FERC_RE = re.compile(r"\b(RM|EL|ER|AD|IC|PL)(\d{2})-(\d{1,4})(?:-(\d{3}))?\b")


def compact(docket_id: str) -> str:
    """Normalize a docket number for comparison: A.24-11-007 -> A2411007."""
    return re.sub(r"[^A-Z0-9]", "", docket_id.upper())


def find_docket_numbers(text: str) -> set[str]:
    """Every docket-like number in the text, compacted."""
    found: set[str] = set()
    for m in ACC_RE.finditer(text):
        found.add(compact(m.group(0)))
    for m in CPUC_RE.finditer(text):
        found.add("".join(m.groups()))
    for m in FERC_RE.finditer(text):
        prefix, year, num, sub = m.groups()
        found.add(f"{prefix}{year}{num}{sub or '000'}")
    return found


def match_dockets(text: str, dockets: Iterable["Docket"]) -> list["Docket"]:
    """Watched dockets referenced in the text, by number or alias."""
    numbers = find_docket_numbers(text)
    lowered = text.lower()
    hits = []
    for d in dockets:
        if d.key in numbers:
            hits.append(d)
            continue
        if any(alias.lower() in lowered for alias in d.aliases if len(alias) >= 4):
            hits.append(d)
    return hits
