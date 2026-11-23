"""Assemble the weekly digest as Markdown."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

from .config import Config
from .models import Filing, KeyDate
from .sources import SourceReport

MAT_ORDER = {"high": 0, "medium": 1, "low": 2, "": 1}


def fmt_date(iso: str, with_year: bool = True) -> str:
    if not iso:
        return "date not listed"
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}, {d.year}" if with_year else f"{d:%b} {d.day}"


def fmt_range(start: date, end: date) -> str:
    if start.year != end.year:
        return f"{fmt_date(start.isoformat())} to {fmt_date(end.isoformat())}"
    if start.month == end.month:
        return f"{start:%B} {start.day} to {end.day}, {end.year}"
    return f"{start:%B} {start.day} to {end:%B} {end.day}, {end.year}"


@dataclass
class Digest:
    week_end: date
    start: date
    bottom_line: str
    markdown: str
    n_filings: int
    n_press: int
    path: Path | None = None


def upcoming_dates(all_filings: list[Filing], after: date, limit: int = 12) -> list[tuple[KeyDate, Filing]]:
    seen: set[tuple[str, str]] = set()
    out = []
    for f in all_filings:
        for k in f.key_dates:
            if k.date <= after.isoformat():
                continue
            key = (k.date, k.event.lower()[:60])
            if key in seen:
                continue
            seen.add(key)
            out.append((k, f))
    out.sort(key=lambda kf: kf[0].date)
    return out[:limit]


def build(config: Config, window: list[Filing], all_filings: list[Filing], start: date, end: date,
          bottom_line: str, reports: list[SourceReport] | None = None, note: str = "") -> Digest:
    docs = [f for f in window if not f.is_press]
    press = [f for f in window if f.is_press]
    by_docket: dict[str, list[Filing]] = defaultdict(list)
    for f in docs:
        by_docket[f.docket_id].append(f)
    press_by_docket: dict[str, list[Filing]] = defaultdict(list)
    for f in press:
        press_by_docket[f.docket_id].append(f)

    def docket_rank(docket_id: str) -> tuple[int, str]:
        best = min((MAT_ORDER.get(f.materiality, 1) for f in by_docket.get(docket_id, [])), default=3)
        return (best, docket_id)

    active = sorted(set(by_docket) | set(press_by_docket), key=docket_rank)
    quiet = [d for d in config.dockets if d.id not in active]

    lines = [
        f"# Week of {fmt_date(end.isoformat())}",
        "",
        f"*Covers {fmt_range(start, end)}.{(' ' + note) if note else ''}*",
        "",
        f"**Bottom line:** {bottom_line}",
        "",
    ]

    for docket_id in active:
        d = config.docket(docket_id)
        title = d.title if d else docket_id
        lines += [f"## {docket_id}: {title}", ""]
        filings = sorted(by_docket.get(docket_id, []),
                         key=lambda f: (MAT_ORDER.get(f.materiality, 1), f.filed_date))
        substantive = [f for f in filings if f.materiality != "low"]
        procedural = [f for f in filings if f.materiality == "low"]
        for f in substantive:
            meta = " · ".join(x for x in [fmt_date(f.filed_date), f.doc_type, f.filed_by] if x)
            lines += [f"**[{f.title}]({f.url})**  ", f"{meta}", ""]
            if f.what_it_says:
                lines += [f"- **What it says:** {f.what_it_says}"]
            if f.why_it_matters:
                lines += [f"- **Why it matters:** {f.why_it_matters}"]
            lines += [""]
        if procedural:
            links = ", ".join(f"[{f.title}]({f.url})" for f in procedural)
            lines += [f"*Procedural ({len(procedural)}):* {links}", ""]
        if press_by_docket.get(docket_id):
            items = "; ".join(
                f"[{f.title}]({f.url}) ({f.outlet or 'news'}, {fmt_date(f.filed_date, with_year=False)})"
                for f in press_by_docket[docket_id]
            )
            lines += [f"*In the press:* {items}", ""]

    if quiet:
        lines += ["## No new filings found", ""] + [f"- {d.id}: {d.title}" for d in quiet] + [""]

    known_then = [f for f in all_filings if (f.first_seen or "") <= end.isoformat()]
    upcoming = upcoming_dates(known_then, after=end)
    if upcoming:
        lines += ["## Upcoming dates", ""]
        for k, f in upcoming:
            lines += [f"- **{fmt_date(k.date)}:** {k.event} ({f.docket_id})"]
        lines += [""]

    if reports:
        lines += ["## How this run went", "", "| Source | Status | Items | Note |", "| --- | --- | --- | --- |"]
        for r in reports:
            status = "ok" if r.ok else "failed"
            r_note = r.note or "; ".join(r.errors)[:160]
            lines += [f"| {r.name} | {status} | {r.found} | {r_note} |"]
        lines += [""]

    return Digest(week_end=end, start=start, bottom_line=bottom_line, markdown="\n".join(lines).rstrip() + "\n",
                  n_filings=len(docs), n_press=len(press))


def write(digest: Digest, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest.week_end.isoformat()}.md"
    front = {
        "week_end": digest.week_end.isoformat(),
        "start": digest.start.isoformat(),
        "bottom_line": digest.bottom_line,
        "filings": digest.n_filings,
        "press": digest.n_press,
    }
    path.write_text("---\n" + yaml.safe_dump(front, sort_keys=False, allow_unicode=True) + "---\n\n"
                    + digest.markdown, encoding="utf-8")
    digest.path = path
    return path


def read_front_matter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    if text.startswith("---\n"):
        _, front, body = text.split("---\n", 2)
        return yaml.safe_load(front) or {}, body.lstrip()
    return {}, text
