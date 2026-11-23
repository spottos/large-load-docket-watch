"""Plain-language summaries of filings, written by Claude.

Without an ANTHROPIC_API_KEY the tool still runs: it falls back to metadata-only
summaries so the pipeline, tests and site build never depend on the API.
"""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from typing import Iterable

from .config import Config, Docket
from .models import Filing, KeyDate

PROCEDURAL = re.compile(
    r"certificate of service|notice of appearance|ex ?parte|notice of availability|"
    r"proof of service|substitution of counsel|request for intervention|errata",
    re.I,
)
HIGH_SIGNAL = re.compile(
    r"\bdecision\b|proposed decision|resolution|ruling|recommended opinion|settlement|tariff|"
    r"application|order\b|scoping memo|staff report|staff proposal",
    re.I,
)

SYSTEM = """You write a weekly regulatory digest for an energy procurement analyst who tracks \
data center and large-load tariffs at the Arizona Corporation Commission, the California \
Public Utilities Commission and FERC.

Write in plain, specific language. Name parties, dollar figures, megawatts, dates and \
positions. No hype, no filler, no em dashes. If the text does not support a claim, leave \
it out. Focus on: cost allocation, minimum bills and demand charges, contract terms and \
collateral, interconnection and energization timelines, load flexibility, and who pays \
for network upgrades."""

FILING_PROMPT = """Docket: {docket_id} ({commission}) - {docket_title}
Why we watch it: {why}

Filing: {title}
Type: {doc_type}
Filed by: {filed_by}
Date: {filed_date}

Document text (may be truncated):
<document>
{text}
</document>

Return JSON only, with these keys:
  "what_it_says": two or three sentences on the substance.
  "why_it_matters": one sentence on what it signals for speed to power or deal structure.
  "materiality": "high" (decision, proposed decision, ruling that changes scope or schedule, \
new tariff terms, a new application), "medium" (substantive party positions such as testimony, \
comments, briefs), or "low" (procedural).
  "key_dates": a list of {{"date": "YYYY-MM-DD", "event": "..."}} for future hearings, comment \
deadlines, votes or effective dates named in the text. Empty list if none."""

BOTTOM_LINE_PROMPT = """Here are this week's summarized filings, grouped by docket:

{items}

Write the digest's bottom line: two or three sentences naming the one or two developments \
that matter most for data center speed to power and cost, and why. Plain text, no preamble, \
no em dashes."""


def _strip_dashes(text: str) -> str:
    return re.sub(r"\s*\u2014\s*", ", ", text or "").strip()


def _parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in model output")
    return json.loads(m.group(0))


class Summarizer:
    def __init__(self, config: Config, use_llm: bool | None = None, client=None):
        self.config = config
        self.model = config.settings.get("llm_model", "claude-sonnet-5-5")
        if use_llm is None:
            use_llm = bool(os.environ.get("ANTHROPIC_API_KEY"))
        self.client = client
        if use_llm and self.client is None:
            import anthropic  # imported lazily so the fallback path needs no API package

            self.client = anthropic.Anthropic()
        self.calls = 0

    @property
    def uses_llm(self) -> bool:
        return self.client is not None

    def _ask(self, prompt: str, max_tokens: int = 800) -> str:
        self.calls += 1
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(getattr(b, "text", "") for b in resp.content)

    # -- per filing ---------------------------------------------------------

    def summarize(self, filing: Filing, docket: Docket, doc_text: str) -> Filing:
        if filing.is_summarized or filing.is_press:
            return filing
        label = f"{filing.doc_type} {filing.title}"
        if PROCEDURAL.search(label):
            filing.what_it_says = "Procedural filing."
            filing.materiality = "low"
            return filing
        if self.uses_llm and (doc_text or filing.excerpt or filing.title):
            try:
                data = _parse_json(self._ask(FILING_PROMPT.format(
                    docket_id=docket.id, commission=docket.commission, docket_title=docket.title,
                    why=docket.why, title=filing.title, doc_type=filing.doc_type or "unknown",
                    filed_by=filing.filed_by or "unknown", filed_date=filing.filed_date or "unknown",
                    text=(doc_text or filing.excerpt or "(document text unavailable; use the metadata)")[:60000],
                )))
                filing.what_it_says = _strip_dashes(data.get("what_it_says", ""))
                filing.why_it_matters = _strip_dashes(data.get("why_it_matters", ""))
                m = str(data.get("materiality", "")).lower()
                filing.materiality = m if m in {"high", "medium", "low"} else "medium"
                filing.key_dates = [
                    KeyDate(date=k["date"], event=_strip_dashes(k["event"]))
                    for k in data.get("key_dates", []) or []
                    if isinstance(k, dict) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(k.get("date", "")))
                ]
                return filing
            except Exception as exc:  # keep the run alive; fall through to metadata summary
                filing.why_it_matters = f"(summary unavailable: {exc.__class__.__name__})"
        return self._fallback(filing)

    @staticmethod
    def _fallback(filing: Filing) -> Filing:
        who = f" by {filing.filed_by}" if filing.filed_by else ""
        kind = filing.doc_type or "Filing"
        filing.what_it_says = filing.excerpt[:400] if filing.excerpt else f"{kind} filed{who}."
        filing.materiality = "high" if HIGH_SIGNAL.search(f"{filing.doc_type} {filing.title}") else "medium"
        return filing

    # -- whole digest ------------------------------------------------------

    def bottom_line(self, filings: Iterable[Filing]) -> str:
        docs = [f for f in filings if not f.is_press and f.materiality != "low"]
        if not docs:
            return "No material new filings this week."
        if self.uses_llm:
            grouped: dict[str, list[str]] = defaultdict(list)
            for f in docs:
                grouped[f.docket_id].append(f"- [{f.materiality}] {f.filed_date} {f.title}: {f.what_it_says}")
            items = "\n\n".join(f"{k}\n" + "\n".join(v) for k, v in grouped.items())
            try:
                return _strip_dashes(self._ask(BOTTOM_LINE_PROMPT.format(items=items), max_tokens=300))
            except Exception:
                pass
        order = {"high": 0, "medium": 1, "low": 2}
        top = sorted(docs, key=lambda f: (order.get(f.materiality, 1), f.filed_date))[0]
        n = len(docs)
        return (f"{n} substantive filing{'s' if n != 1 else ''} this week. "
                f"Most significant: {top.title} ({top.docket_id}).")
