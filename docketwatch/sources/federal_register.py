"""FERC notices and rules published in the Federal Register, via its public JSON API."""

from __future__ import annotations

from datetime import date

import requests

from ..config import Config, Docket
from ..models import Filing
from .http import USER_AGENT

API = "https://www.federalregister.gov/api/v1/documents.json"


def parse_results(payload: dict, docket: Docket, since: date) -> list[Filing]:
    out = []
    for r in payload.get("results", []) or []:
        pub = r.get("publication_date", "")
        if pub and pub < since.isoformat():
            continue
        out.append(
            Filing(
                commission=docket.commission,
                docket_id=docket.id,
                title=r.get("title", "").strip(),
                url=r.get("html_url") or r.get("pdf_url") or "",
                source="federal_register",
                filed_date=pub,
                doc_type=r.get("type", ""),
                filed_by=", ".join(a.get("name", "") for a in r.get("agencies", []) if a.get("name")),
                excerpt=(r.get("abstract") or "").strip(),
            )
        )
    return out


def fetch(config: Config, since: date, session: requests.Session | None = None) -> list[Filing]:
    s = session or requests.Session()
    filings: list[Filing] = []
    for d in config.dockets:
        if not d.federal_register:
            continue
        params = {
            "conditions[docket_id]": d.id,
            "order": "newest",
            "per_page": 20,
            "fields[]": ["title", "type", "publication_date", "html_url", "pdf_url", "agencies", "abstract"],
        }
        resp = s.get(API, params=params, headers={"User-Agent": USER_AGENT}, timeout=30)
        resp.raise_for_status()
        filings += parse_results(resp.json(), d, since)
    return filings
