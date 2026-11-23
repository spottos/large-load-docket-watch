"""Append-only JSON Lines store of every filing the tool has seen.

The file lives in the repo (data/filings.jsonl) so the history is versioned by git
and the GitHub Action can commit new rows after each run.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Iterable

from .models import Filing


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._rows: dict[str, Filing] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    f = Filing.from_dict(json.loads(line))
                    self._rows[f.uid] = f

    def __len__(self) -> int:
        return len(self._rows)

    def __contains__(self, uid: str) -> bool:
        return uid in self._rows

    def all(self) -> list[Filing]:
        return sorted(self._rows.values(), key=lambda f: (f.filed_date or f.first_seen, f.title), reverse=True)

    def add_new(self, filings: Iterable[Filing], today: date) -> list[Filing]:
        """Add filings not seen before. Returns only the new ones."""
        new = []
        for f in filings:
            if f.uid in self._rows:
                continue
            f.first_seen = f.first_seen or today.isoformat()
            self._rows[f.uid] = f
            new.append(f)
        return new

    def update(self, filing: Filing) -> None:
        self._rows[filing.uid] = filing

    def between(self, start: date, end: date) -> list[Filing]:
        """Filings first seen in [start, end], inclusive."""
        s, e = start.isoformat(), end.isoformat()
        return [f for f in self.all() if s <= f.first_seen <= e]

    def for_docket(self, docket_id: str) -> list[Filing]:
        return [f for f in self.all() if f.docket_id == docket_id]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rows = sorted(self._rows.values(), key=lambda f: (f.first_seen, f.uid))
        text = "\n".join(json.dumps(f.to_dict(), ensure_ascii=False, sort_keys=True) for f in rows)
        self.path.write_text(text + "\n" if text else "", encoding="utf-8")
