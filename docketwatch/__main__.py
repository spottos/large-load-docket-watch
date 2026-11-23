"""Command line entry point.

  python -m docketwatch run              weekly run: collect, summarize, write digest
  python -m docketwatch site             build the static site into _site/
  python -m docketwatch digest --end D   rebuild a digest for a past week from stored data
  python -m docketwatch check            validate config and show which credentials are set
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import ROOT, load_config
from .pipeline import DIGEST_DIR, STORE_PATH, RunOptions, rebuild_digest, run
from .notify import send_digest
from .site import build_site
from .store import Store


def local_today(tz: str) -> date:
    return datetime.now(ZoneInfo(tz)).date()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="docketwatch", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=str(ROOT / "config" / "dockets.yaml"))
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="collect new filings and write this week's digest")
    r.add_argument("--end", type=date.fromisoformat, help="last day of the window (default: today)")
    r.add_argument("--days", type=int, help="window length in days (default from config)")
    r.add_argument("--eml-dir", type=Path, help="read saved .eml files instead of IMAP")
    r.add_argument("--no-llm", action="store_true", help="metadata-only summaries, no API calls")
    r.add_argument("--no-docs", action="store_true", help="do not download filings")
    r.add_argument("--no-news", action="store_true", help="skip the press scan")
    r.add_argument("--no-fr", action="store_true", help="skip the Federal Register")
    r.add_argument("--site", action="store_true", help="also build the site afterwards")
    r.add_argument("--email", action="store_true", help="email the digest to DIGEST_EMAIL_TO")

    d = sub.add_parser("digest", help="rebuild a digest for a past window from stored filings")
    d.add_argument("--end", type=date.fromisoformat, required=True)
    d.add_argument("--days", type=int, default=7)
    d.add_argument("--bottom-line", default="", help="write this bottom line instead of generating one")
    d.add_argument("--note", default="", help="short note printed under the date range")

    s = sub.add_parser("site", help="build the static site")
    s.add_argument("--out", type=Path, default=ROOT / "_site")

    sub.add_parser("check", help="validate config and environment")

    args = p.parse_args(argv)
    config = load_config(args.config)
    tz = config.settings.get("timezone", "America/Los_Angeles")

    if args.cmd == "check":
        print(f"Config OK: {len(config.dockets)} dockets "
              f"({', '.join(sorted({x.commission for x in config.dockets}))})")
        for var in ("IMAP_USER", "IMAP_PASSWORD", "ANTHROPIC_API_KEY"):
            print(f"  {var:18} {'set' if os.environ.get(var) else 'not set'}")
        print(f"Store: {len(Store(STORE_PATH))} filings in {STORE_PATH.relative_to(ROOT)}")
        return 0

    if args.cmd == "run":
        opts = RunOptions(
            end=args.end or local_today(tz),
            days=args.days or int(config.settings.get("lookback_days", 7)),
            eml_dir=args.eml_dir,
            use_llm=False if args.no_llm else None,
            fetch_docs=not args.no_docs,
            news=not args.no_news,
            federal_register=not args.no_fr,
        )
        result = run(config, opts)
        print(f"{len(result.new)} new items. Digest: {result.digest.path.relative_to(ROOT)}")
        for rep in result.reports:
            flag = "ok " if rep.ok else "ERR"
            print(f"  [{flag}] {rep.name}: {rep.found} {rep.note} {'; '.join(rep.errors)[:200]}")
        if args.site:
            build_site(config, Store(STORE_PATH), DIGEST_DIR, ROOT / "_site")
        if args.email:
            try:
                sent = send_digest(result.digest, config.settings.get("site_url", ""))
                print("Digest emailed." if sent else "Email skipped: DIGEST_EMAIL_TO not set.")
            except Exception as exc:  # a mail hiccup should not fail the run
                print(f"Email failed: {exc.__class__.__name__}: {exc}")
        return 0

    if args.cmd == "digest":
        dg = rebuild_digest(config, args.end, args.days, bottom_line=args.bottom_line, note=args.note)
        print(f"Wrote {dg.path.relative_to(ROOT)}")
        return 0

    if args.cmd == "site":
        out = build_site(config, Store(STORE_PATH), DIGEST_DIR, args.out)
        print(f"Site written to {out}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
