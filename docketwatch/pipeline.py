"""One weekly run: collect, de-duplicate, summarize, write the digest."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from .config import ROOT, Config
from .digest import Digest, build, write
from .documents import fetch_text
from .models import Filing
from .sources import SourceReport, acc_email, cpuc_fpss, federal_register, mailbox, news
from .store import Store
from .summarize import Summarizer

DIGEST_DIR = ROOT / "digests"
STORE_PATH = ROOT / "data" / "filings.jsonl"


def short_error(exc: Exception) -> str:
    """One readable line for the run report, e.g. 'ConnectionError reaching news.google.com'."""
    req = getattr(exc, "request", None)
    url = getattr(req, "url", "") or ""
    if url:
        from urllib.parse import urlparse
        return f"{exc.__class__.__name__} reaching {urlparse(url).netloc}"
    return f"{exc.__class__.__name__}: {exc}"[:200]


@dataclass
class RunOptions:
    end: date
    days: int = 7
    eml_dir: Path | None = None
    use_llm: bool | None = None   # None = use the API if ANTHROPIC_API_KEY is set
    fetch_docs: bool = True
    news: bool = True
    federal_register: bool = True
    write_digest: bool = True

    @property
    def start(self) -> date:
        return self.end - timedelta(days=self.days - 1)


@dataclass
class RunResult:
    digest: Digest
    new: list[Filing]
    reports: list[SourceReport] = field(default_factory=list)


def collect_email(config: Config, opts: RunOptions) -> tuple[list[Filing], list[SourceReport]]:
    reports = [SourceReport("CPUC subscription emails"), SourceReport("ACC docket emails")]
    cpuc_r, acc_r = reports
    if opts.eml_dir:
        msgs = mailbox.load_eml_dir(opts.eml_dir)
        note = f"read {len(msgs)} saved emails"
    elif os.environ.get("IMAP_USER") and os.environ.get("IMAP_PASSWORD"):
        try:
            msgs = mailbox.fetch_imap(opts.start - timedelta(days=1), cpuc_fpss.SENDERS[:1] + acc_email.SENDERS)
            note = ""
        except Exception as exc:
            for r in reports:
                r.ok, r.errors = False, [f"IMAP error: {exc.__class__.__name__}: {exc}"[:200]]
            return [], reports
    else:
        for r in reports:
            r.ok, r.note = False, "inbox not configured (set IMAP_USER and IMAP_PASSWORD)"
        return [], reports

    filings: list[Filing] = []
    for msg in msgs:
        sender = (msg.get("From") or "").lower()
        try:
            if "cpuc.ca.gov" in sender:
                got = cpuc_fpss.parse_fpss(msg, config)
                cpuc_r.found += len(got)
            elif "azcc.gov" in sender:
                got = acc_email.parse_acc(msg, config)
                acc_r.found += len(got)
            else:
                continue
            filings += got
        except Exception as exc:
            target = cpuc_r if "cpuc" in sender else acc_r
            target.errors.append(f"could not parse '{msg.get('Subject', '')[:60]}': {exc.__class__.__name__}")
    for r in reports:
        r.note = r.note or note
    return filings, reports


def collect(config: Config, opts: RunOptions) -> tuple[list[Filing], list[SourceReport]]:
    filings, reports = collect_email(config, opts)
    if opts.federal_register:
        r = SourceReport("Federal Register (FERC)")
        try:
            got = federal_register.fetch(config, opts.start)
            r.found = len(got)
            filings += got
        except Exception as exc:
            r.ok, r.errors = False, [short_error(exc)]
        reports.append(r)
    if opts.news:
        r = SourceReport("Press (Google News RSS)")
        try:
            got = news.fetch(config, opts.start, opts.end)
            r.found = len(got)
            filings += got
        except Exception as exc:
            r.ok, r.errors = False, [short_error(exc)]
        reports.append(r)
    return filings, reports


def run(config: Config, opts: RunOptions, store: Store | None = None) -> RunResult:
    store = store if store is not None else Store(STORE_PATH)
    found, reports = collect(config, opts)
    new = store.add_new(found, today=opts.end)

    summarizer = Summarizer(config, use_llm=opts.use_llm)
    max_pages = int(config.settings.get("max_pdf_pages", 25))
    max_chars = int(config.settings.get("max_pdf_chars", 60000))
    doc_report = SourceReport("Document downloads")
    for f in new:
        if f.is_press:
            continue
        docket = config.docket(f.docket_id)
        text = ""
        if opts.fetch_docs and f.source in {"cpuc_fpss", "acc_email"} and f.url:
            text, err = fetch_text(f.url, max_pages=max_pages, max_chars=max_chars)
            if text:
                doc_report.found += 1
            if err:
                doc_report.errors.append(f"{f.docket_id}: {err}")
        summarizer.summarize(f, docket, text)
        store.update(f)
    if opts.fetch_docs and doc_report.errors:
        doc_report.note = f"{len(doc_report.errors)} of {len([f for f in new if not f.is_press])} could not be read"
    if opts.fetch_docs:
        reports.append(doc_report)
    store.save()

    window = store.between(opts.start, opts.end)
    bottom = summarizer.bottom_line(window)
    digest = build(config, window, store.all(), opts.start, opts.end, bottom, reports)
    if opts.write_digest:
        write(digest, DIGEST_DIR)
    return RunResult(digest=digest, new=new, reports=reports)


def rebuild_digest(config: Config, end: date, days: int, store: Store | None = None,
                   use_llm: bool | None = False, bottom_line: str = "", note: str = "") -> Digest:
    """Write a digest for any past window from what is already in the store."""
    store = store if store is not None else Store(STORE_PATH)
    start = end - timedelta(days=days - 1)
    window = store.between(start, end)
    bottom = bottom_line or Summarizer(config, use_llm=use_llm).bottom_line(window)
    digest = build(config, window, store.all(), start, end, bottom, note=note)
    write(digest, DIGEST_DIR)
    return digest
