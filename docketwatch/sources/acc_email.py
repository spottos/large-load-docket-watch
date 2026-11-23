"""Parse ACC eDocket "Follow a Docket" notification emails.

The ACC emails followers of a docket when new documents are filed. The exact layout is
not documented, so this parser does not depend on it: it finds every link to a docket
document, reads the text around the link, and pulls the docket number, date, filer and
document type from that text. If the email names only one watched docket, links without
their own docket number are assigned to it.
"""

from __future__ import annotations

from email.message import EmailMessage

from ..config import Config
from ..match import match_dockets
from ..models import Filing
from .email_parsing import (
    clean,
    first_date,
    is_generic,
    labeled,
    link_rows_from_html,
    link_rows_from_text,
)
from .mailbox import message_date, message_html_and_text

SENDERS = ["azcc.gov"]


def is_acc_doc(url: str) -> bool:
    u = url.lower()
    return ("docket.images.azcc.gov" in u or "edocket.azcc.gov" in u or u.endswith(".pdf")) and not any(
        s in u for s in ("unsubscribe", "efiling.azcc.gov", "/login", "/faq")
    )


def parse_acc(msg: EmailMessage, config: Config) -> list[Filing]:
    html, text = message_html_and_text(msg)
    subject = clean(msg.get("Subject", ""))
    sent = message_date(msg)
    acc_dockets = [d for d in config.dockets if d.commission == "ACC"]

    rows = link_rows_from_html(html, is_acc_doc) if html else link_rows_from_text(text, is_acc_doc)
    whole = f"{subject} {clean(text) or clean(html)}"
    email_level = match_dockets(whole, acc_dockets)

    filings: list[Filing] = []
    for row in rows:
        dockets = match_dockets(row.context, acc_dockets) or (email_level if len(email_level) == 1 else [])
        if not dockets:
            continue
        title = labeled(row.context, "title") or ("" if is_generic(row.link_text) else row.link_text) or row.context
        for d in dockets:
            filings.append(
                Filing(
                    commission="ACC",
                    docket_id=d.id,
                    title=clean(title)[:300],
                    url=row.url,
                    source="acc_email",
                    filed_date=first_date(row.context) or sent,
                    doc_type=labeled(row.context, "doc_type"),
                    filed_by=labeled(row.context, "filed_by"),
                )
            )
    return filings
