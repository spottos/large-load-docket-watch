"""Render the static site published to GitHub Pages."""

from __future__ import annotations

import shutil
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

import markdown
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import ROOT, Config
from .digest import fmt_date, read_front_matter
from .models import Filing
from .store import Store

TEMPLATES = Path(__file__).parent / "templates"
COLORS = {"ACC": "#b5562b", "CPUC": "#1f5f5b", "FERC": "#8a8173"}


@dataclass
class DigestPage:
    week_end: str
    bottom_line: str
    filings: int
    press: int
    html: str

    @property
    def label(self) -> str:
        return f"Week of {fmt_date(self.week_end)}"

    @property
    def href(self) -> str:
        return f"digests/{self.week_end}.html"


def load_digests(folder: Path) -> list[DigestPage]:
    pages = []
    for p in sorted(folder.glob("*.md"), reverse=True):
        front, body = read_front_matter(p)
        # Drop the H1: the page template prints its own heading.
        body = "\n".join(body.splitlines()[1:]) if body.startswith("# ") else body
        html = markdown.markdown(body, extensions=["tables", "sane_lists"])
        html = html.replace("<a href=\"http", "<a rel=\"noopener\" target=\"_blank\" href=\"http")
        pages.append(DigestPage(
            week_end=str(front.get("week_end", p.stem)),
            bottom_line=front.get("bottom_line", ""),
            filings=int(front.get("filings", 0)),
            press=int(front.get("press", 0)),
            html=html,
        ))
    return pages


def week_end_of(d: date) -> date:
    """The Sunday that closes the week containing d."""
    return d + timedelta(days=(6 - d.weekday()))


def activity_chart(filings: list[Filing], end: date, weeks: int = 12) -> str:
    """Stacked bars of filings per week by commission, as inline SVG."""
    ends = [week_end_of(end) - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    counts: dict[date, Counter] = {e: Counter() for e in ends}
    for f in filings:
        if f.is_press:
            continue
        iso = f.filed_date or f.first_seen
        if not iso:
            continue
        we = week_end_of(date.fromisoformat(iso))
        if we in counts:
            counts[we][f.commission] += 1

    w, h, pad_l, pad_b, pad_t = 340, 170, 22, 24, 10
    plot_w, plot_h = w - pad_l - 8, h - pad_b - pad_t
    top = max([sum(c.values()) for c in counts.values()] + [4])
    bar_w = plot_w / weeks * 0.62
    parts = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Filings per week by commission" class="chart">']
    for tick in range(0, top + 1, max(1, top // 4)):
        y = pad_t + plot_h - plot_h * tick / top
        parts.append(f'<line x1="{pad_l}" x2="{w - 8}" y1="{y:.1f}" y2="{y:.1f}" class="gl"/>')
        parts.append(f'<text x="{pad_l - 6}" y="{y + 4:.1f}" class="tick" text-anchor="end">{tick}</text>')
    for i, e in enumerate(ends):
        x = pad_l + plot_w / weeks * i + (plot_w / weeks - bar_w) / 2
        y = pad_t + plot_h
        for comm in ("ACC", "CPUC", "FERC"):
            n = counts[e][comm]
            if not n:
                continue
            bh = plot_h * n / top
            y -= bh
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
                         f'fill="{COLORS[comm]}"><title>{comm}: {n} in week ending {fmt_date(e.isoformat())}</title></rect>')
        if i % 2 == (weeks - 1) % 2:
            parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{h - 8}" class="tick" text-anchor="middle">'
                         f'{e:%b} {e.day}</text>')
    parts.append("</svg>")
    return "".join(parts)


def rss(config: Config, digests: list[DigestPage], base_url: str) -> str:
    title = escape(config.settings.get("digest_title", "Docket Watch"))
    items = []
    for d in digests[:20]:
        link = f"{base_url.rstrip('/')}/{d.href}" if base_url else d.href
        pub = datetime.fromisoformat(d.week_end).replace(hour=18, tzinfo=timezone.utc)
        items.append(
            f"<item><title>{escape(d.label)}</title><link>{escape(link)}</link>"
            f"<guid>{escape(link)}</guid><pubDate>{format_datetime(pub)}</pubDate>"
            f"<description>{escape(d.bottom_line)}</description></item>"
        )
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            f"<title>{title}</title><link>{escape(base_url or '.')}</link>"
            "<description>Weekly digest of data center and large-load tariff filings at the ACC, CPUC and FERC.</description>"
            + "".join(items) + "</channel></rss>\n")


def build_site(config: Config, store: Store, digest_dir: Path, out: Path) -> Path:
    if out.exists():
        shutil.rmtree(out)
    (out / "digests").mkdir(parents=True)
    (out / "dockets").mkdir(parents=True)
    shutil.copy(TEMPLATES / "style.css", out / "style.css")

    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))
    env.filters["date"] = fmt_date
    digests = load_digests(digest_dir)
    filings = store.all()
    base_url = config.settings.get("site_url", "")
    latest_end = date.fromisoformat(digests[0].week_end) if digests else date.today()

    dockets = []
    for d in config.dockets:
        fs = [f for f in filings if f.docket_id == d.id]
        docs = [f for f in fs if not f.is_press]
        last = max((f.filed_date or f.first_seen for f in docs), default="")
        dockets.append({"d": d, "count": len(docs), "press": len(fs) - len(docs), "last": last,
                        "url": config.docket_url(d), "commission_name": config.commission_name(d.commission)})

    common = dict(config=config, title=config.settings.get("digest_title", "Docket Watch"),
                  built=date.today().isoformat(), colors=COLORS)

    (out / "index.html").write_text(env.get_template("index.html").render(
        **common, root=".", latest=digests[0] if digests else None, archive=digests[1:],
        dockets=dockets, chart=activity_chart(filings, latest_end), total=len([f for f in filings if not f.is_press]),
    ), encoding="utf-8")

    for i, dg in enumerate(digests):
        newer = digests[i - 1] if i > 0 else None
        older = digests[i + 1] if i + 1 < len(digests) else None
        (out / dg.href).write_text(env.get_template("digest.html").render(
            **common, root="..", digest=dg, newer=newer, older=older), encoding="utf-8")

    for row in dockets:
        d = row["d"]
        fs = [f for f in filings if f.docket_id == d.id]
        (out / "dockets" / f"{d.slug}.html").write_text(env.get_template("docket.html").render(
            **common, root="..", row=row, docs=[f for f in fs if not f.is_press],
            press=[f for f in fs if f.is_press]), encoding="utf-8")

    (out / "feed.xml").write_text(rss(config, digests, base_url), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out
