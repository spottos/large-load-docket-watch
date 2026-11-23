"""Download a filing and extract its text for the summarizer."""

from __future__ import annotations

import io
import time

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

from .sources.http import USER_AGENT

_last_request = 0.0


def _throttle(seconds: float = 2.0) -> None:
    global _last_request
    wait = _last_request + seconds - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_request = time.monotonic()


def pdf_text(data: bytes, max_pages: int, max_chars: int) -> str:
    reader = PdfReader(io.BytesIO(data))
    parts = []
    total = 0
    for page in reader.pages[:max_pages]:
        t = page.extract_text() or ""
        parts.append(t)
        total += len(t)
        if total >= max_chars:
            break
    return "\n".join(parts)[:max_chars]


def fetch_text(url: str, max_pages: int = 25, max_chars: int = 60000,
               session: requests.Session | None = None) -> tuple[str, str]:
    """Return (text, error). Never raises: a failed download just means a thinner summary."""
    s = session or requests.Session()
    try:
        _throttle()
        resp = s.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
        resp.raise_for_status()
    except requests.RequestException as exc:
        return "", f"download failed: {exc.__class__.__name__}"

    data = resp.content
    ctype = resp.headers.get("Content-Type", "").lower()
    try:
        if data[:5] == b"%PDF-" or "pdf" in ctype:
            text = pdf_text(data, max_pages, max_chars)
            if len(text.strip()) < 200:
                return text, "little extractable text (possibly a scanned PDF)"
            return text, ""
        if "html" in ctype:
            soup = BeautifulSoup(data, "html.parser")
            for tag in soup(["script", "style", "nav", "header", "footer"]):
                tag.decompose()
            return soup.get_text("\n", strip=True)[:max_chars], ""
    except Exception as exc:  # pypdf raises a wide range of errors on odd files
        return "", f"could not read document: {exc.__class__.__name__}"
    return "", f"unsupported content type: {ctype or 'unknown'}"
