"""Read commission notification emails from an IMAP inbox, or from .eml files for tests."""

from __future__ import annotations

import email
import imaplib
import os
from datetime import date
from email import policy
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from pathlib import Path


def load_eml_dir(folder: Path | str) -> list[EmailMessage]:
    """Load saved .eml files. Used by tests and for replaying a saved inbox."""
    msgs = []
    for p in sorted(Path(folder).glob("*.eml")):
        msgs.append(email.message_from_bytes(p.read_bytes(), policy=policy.default))
    return msgs


def fetch_imap(since: date, senders: list[str]) -> list[EmailMessage]:
    """Fetch messages from the given sender domains received on or after `since`.

    Credentials come from environment variables (GitHub Actions secrets):
      IMAP_HOST      default imap.gmail.com
      IMAP_USER      the inbox address subscribed to the dockets
      IMAP_PASSWORD  an app password, not the account password
      IMAP_FOLDER    default INBOX
    """
    host = os.environ.get("IMAP_HOST", "imap.gmail.com")
    user = os.environ["IMAP_USER"]
    password = os.environ["IMAP_PASSWORD"]
    folder = os.environ.get("IMAP_FOLDER", "INBOX")

    since_str = since.strftime("%d-%b-%Y")
    msgs: list[EmailMessage] = []
    with imaplib.IMAP4_SSL(host) as conn:
        conn.login(user, password)
        conn.select(folder, readonly=True)
        seen_ids: set[bytes] = set()
        for sender in senders:
            status, data = conn.search(None, "SINCE", since_str, "FROM", f'"{sender}"')
            if status != "OK" or not data or not data[0]:
                continue
            for num in data[0].split():
                if num in seen_ids:
                    continue
                seen_ids.add(num)
                status, parts = conn.fetch(num, "(RFC822)")
                if status == "OK" and parts and isinstance(parts[0], tuple):
                    msgs.append(email.message_from_bytes(parts[0][1], policy=policy.default))
    return msgs


def message_html_and_text(msg: EmailMessage) -> tuple[str, str]:
    """Return (html, plain_text) bodies. Either may be empty."""
    html = text = ""
    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        if ctype == "text/html" and not html:
            html = part.get_content()
        elif ctype == "text/plain" and not text:
            text = part.get_content()
    return html, text


def message_date(msg: EmailMessage) -> str:
    """ISO date the message was sent, or empty."""
    try:
        dt = parsedate_to_datetime(msg["Date"])
        return dt.date().isoformat()
    except (TypeError, ValueError):
        return ""
