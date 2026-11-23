"""Shared helpers for pulling document rows out of notification emails."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from bs4 import BeautifulSoup, Tag

DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
FILED_BY_ON_RE = re.compile(r"filed by\s+(.+?)\s+on\s+(\d{1,2}/\d{1,2}/\d{4})", re.I)
LABEL_RE = {
    "filed_by": re.compile(r"(?:filed by|filer|submitted by)\s*:[ \t]*(.+)", re.I),
    "doc_type": re.compile(r"(?:document type|doc type|type)\s*:[ \t]*(.+)", re.I),
    "title": re.compile(r"(?:description|title|document)\s*:[ \t]*(.+)", re.I),
}
GENERIC_LINK_TEXT = {"view", "click here", "here", "pdf", "link", "download", "open", "view document"}


@dataclass
class LinkRow:
    url: str
    link_text: str
    context: str  # text of the table row, list item or paragraph around the link


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def clean_lines(text: str) -> str:
    """Collapse spaces inside lines but keep line breaks, so 'Label: value' lines stay apart."""
    lines = (re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in (text or "").splitlines())
    return "\n".join(ln for ln in lines if ln)


def first_date(text: str) -> str:
    """First date in the text as ISO, or empty."""
    m = DATE_RE.search(text)
    if m:
        mo, d, y = (int(x) for x in m.groups())
        try:
            return datetime(y, mo, d).date().isoformat()
        except ValueError:
            pass
    m = ISO_RE.search(text)
    return m.group(0) if m else ""


def _container(a: Tag) -> Tag:
    for name in ("tr", "li", "p"):
        parent = a.find_parent(name)
        if parent is not None:
            return parent
    return a.parent if isinstance(a.parent, Tag) else a


def link_rows_from_html(html: str, url_filter) -> list[LinkRow]:
    soup = BeautifulSoup(html, "html.parser")
    rows: list[LinkRow] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        url = a["href"].strip()
        if not url_filter(url) or url in seen:
            continue
        seen.add(url)
        rows.append(LinkRow(url=url, link_text=clean(a.get_text()), context=clean_lines(_container(a).get_text("\n"))))
    return rows


URL_IN_TEXT = re.compile(r"https?://[^\s<>\"')\]]+")


def link_rows_from_text(text: str, url_filter) -> list[LinkRow]:
    """Plain-text emails: treat the paragraph around each URL as its context."""
    rows: list[LinkRow] = []
    seen: set[str] = set()
    blocks = re.split(r"\n\s*\n", text)
    for block in blocks:
        for m in URL_IN_TEXT.finditer(block):
            url = m.group(0).rstrip(".,;")
            if not url_filter(url) or url in seen:
                continue
            seen.add(url)
            rows.append(LinkRow(url=url, link_text="", context=clean_lines(block.replace(url, " "))))
    return rows


def labeled(context: str, field: str) -> str:
    """Value after a label like 'Filed By:' in a context block."""
    m = LABEL_RE[field].search(context)
    if not m:
        return ""
    value = m.group(1).split("\n")[0]
    # Single-line layouts: stop at the next 'Some Label:' so 'Filed By: RUCO Document Type: Comments' splits.
    value = re.split(r"\s+(?:[A-Z][A-Za-z]*\s){0,2}[A-Z][A-Za-z]*\s*:", value)[0]
    return clean(value)[:200]


def is_generic(link_text: str) -> bool:
    return clean(link_text).lower() in GENERIC_LINK_TEXT or len(clean(link_text)) < 6
