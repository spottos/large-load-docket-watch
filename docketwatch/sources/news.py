"""Press coverage of watched dockets via Google News RSS search.

Press items are listed by headline, outlet and link only. The tool does not copy or
summarize article text.
"""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import requests

from ..config import Config, Docket
from ..models import Filing
from .http import USER_AGENT

FEED = "https://news.google.com/rss/search?q={q}+when:{days}d&hl=en-US&gl=US&ceid=US:en"


def parse_feed(xml_text: str, docket: Docket, since: date) -> list[Filing]:
    root = ET.fromstring(xml_text)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        outlet_el = item.find("source")
        outlet = (outlet_el.text or "").strip() if outlet_el is not None else ""
        try:
            pub = parsedate_to_datetime(item.findtext("pubDate") or "").date()
        except (TypeError, ValueError):
            continue
        if pub < since:
            continue
        if outlet and title.endswith(f" - {outlet}"):
            title = title[: -len(outlet) - 3]
        out.append(
            Filing(
                commission=docket.commission,
                docket_id=docket.id,
                title=title,
                url=link,
                source="news",
                filed_date=pub.isoformat(),
                outlet=outlet,
            )
        )
    return out


def fetch(config: Config, since: date, today: date, session: requests.Session | None = None) -> list[Filing]:
    s = session or requests.Session()
    days = max(1, (today - since).days + 1)
    filings: list[Filing] = []
    seen_titles: set[str] = set()
    for d in config.dockets:
        for q in d.news:
            resp = s.get(FEED.format(q=quote_plus(q), days=days), headers={"User-Agent": USER_AGENT}, timeout=30)
            resp.raise_for_status()
            for f in parse_feed(resp.text, d, since):
                key = f"{d.id}|{f.title.lower()}"
                if key not in seen_titles:
                    seen_titles.add(key)
                    filings.append(f)
            time.sleep(1)  # be gentle
    return filings
