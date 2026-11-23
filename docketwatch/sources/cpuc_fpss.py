"""Parse CPUC Subscription Service (FPSS) notification emails.

FPSS emails come from fpss-no-reply@cpuc.ca.gov with a subject like
"CPUC-FPSS Subscription: 'A2411007'". The body is an HTML table with the columns
Proceeding # | Title | Link | Publish Date/Time | Document Type. A title reads like
"Scoping Ruling filed by ALJ/CPUC on 01/13/2026 Conf# 71105".
"""

from __future__ import annotations

import re
from email.message import EmailMessage

from bs4 import BeautifulSoup

from ..config import Config
from ..match import match_dockets
from ..models import Filing
from .email_parsing import FILED_BY_ON_RE, clean, first_date, link_rows_from_text
from .mailbox import message_date, message_html_and_text

SENDERS = ["fpss-no-reply@cpuc.ca.gov", "cpuc.ca.gov"]


def is_cpuc_doc(url: str) -> bool:
    return "cpuc.ca.gov" in url.lower() and not any(
        s in url.lower() for s in ("subscribecpuc", "manage", "delete", "unsubscribe", "fpss.cpuc")
    )


def _header_map(cells: list[str]) -> dict[str, int]:
    names = {
        "proceeding": ("proceeding",),
        "title": ("title", "description"),
        "link": ("link",),
        "published": ("publish", "date"),
        "doc_type": ("document type", "type"),
    }
    out: dict[str, int] = {}
    for i, c in enumerate(cells):
        lc = c.lower()
        for key, needles in names.items():
            if key not in out and any(n in lc for n in needles):
                out[key] = i
                break
    return out


def _filing_from_parts(config: Config, proceeding: str, title: str, url: str, published: str,
                       doc_type: str, fallback_date: str) -> list[Filing]:
    text = f"{proceeding} {title}"
    dockets = match_dockets(text, config.dockets)
    filed_by, filed_date = "", ""
    m = FILED_BY_ON_RE.search(title)
    if m:
        filed_by = clean(m.group(1))
        filed_date = first_date(m.group(2))
    filed_date = filed_date or first_date(published) or fallback_date
    title = re.sub(r"\s*Conf#\s*\d+.*$", "", clean(title)).strip()
    return [
        Filing(
            commission="CPUC",
            docket_id=d.id,
            title=title,
            url=url,
            source="cpuc_fpss",
            filed_date=filed_date,
            doc_type=clean(doc_type),
            filed_by=filed_by,
        )
        for d in dockets
    ]


def parse_fpss(msg: EmailMessage, config: Config) -> list[Filing]:
    html, text = message_html_and_text(msg)
    sent = message_date(msg)
    filings: list[Filing] = []

    if html:
        soup = BeautifulSoup(html, "html.parser")
        header: dict[str, int] | None = None
        for tr in soup.find_all("tr"):
            cells = tr.find_all(["td", "th"], recursive=False)
            texts = [clean(c.get_text(" ")) for c in cells]
            if header is None:
                hm = _header_map(texts)
                if "proceeding" in hm and "title" in hm:
                    header = hm
                continue
            link = tr.find("a", href=True)
            if not link or not is_cpuc_doc(link["href"]):
                continue

            def col(key: str) -> str:
                i = header.get(key)  # type: ignore[union-attr]
                return texts[i] if i is not None and i < len(texts) else ""

            filings += _filing_from_parts(
                config, col("proceeding"), col("title"), link["href"].strip(),
                col("published"), col("doc_type"), sent,
            )

    if not filings:
        # Layout changed or plain-text email: fall back to link-plus-context parsing.
        body = text or (BeautifulSoup(html, "html.parser").get_text("\n") if html else "")
        for row in link_rows_from_text(body, is_cpuc_doc):
            filings += _filing_from_parts(config, "", row.context, row.url, row.context, "", sent)

    return filings
