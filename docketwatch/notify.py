"""Optional: email the finished digest to yourself through the same inbox account."""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage

import markdown

from .digest import Digest, fmt_date


def send_digest(digest: Digest, site_url: str = "") -> bool:
    """Send if DIGEST_EMAIL_TO is set. Uses IMAP_USER / IMAP_PASSWORD for SMTP login."""
    to = os.environ.get("DIGEST_EMAIL_TO")
    user, password = os.environ.get("IMAP_USER"), os.environ.get("IMAP_PASSWORD")
    if not (to and user and password):
        return False
    html = markdown.markdown(digest.markdown, extensions=["tables", "sane_lists"])
    if site_url:
        html += f'<p><a href="{site_url}">Read on the web</a></p>'
    msg = EmailMessage()
    msg["Subject"] = f"Large-Load Docket Watch: week of {fmt_date(digest.week_end.isoformat())}"
    msg["From"], msg["To"] = user, to
    msg.set_content(digest.markdown)
    msg.add_alternative(f"<html><body style='font-family:Georgia,serif;max-width:680px'>{html}</body></html>",
                        subtype="html")
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    with smtplib.SMTP_SSL(host, int(os.environ.get("SMTP_PORT", "465"))) as s:
        s.login(user, password)
        s.send_message(msg)
    return True
