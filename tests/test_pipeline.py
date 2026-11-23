"""Offline tests. No network, no API key, no inbox needed."""

import json
from datetime import date
from pathlib import Path

import pytest

from docketwatch import pipeline
from docketwatch.config import load_config
from docketwatch.digest import build
from docketwatch.match import compact, find_docket_numbers, match_dockets
from docketwatch.models import Filing, KeyDate
from docketwatch.site import activity_chart, build_site
from docketwatch.sources import acc_email, cpuc_fpss, federal_register, mailbox, news
from docketwatch.store import Store
from docketwatch.summarize import Summarizer

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def config():
    return load_config()


def test_compact_and_find():
    assert compact("A.24-11-007") == "A2411007"
    found = find_docket_numbers("See A.24-11-007, R2604009, E-01345A-25-0105 and RM26-4-000.")
    assert {"A2411007", "R2604009", "E01345A250105", "RM264000"} <= found


def test_match_by_alias(config):
    hits = match_dockets("Draft Resolution E-5455 on the Google agreement", config.dockets)
    assert [d.id for d in hits] == ["AL-7785-E"]


def test_cpuc_fpss_parser(config):
    msg = [m for m in mailbox.load_eml_dir(FIX / "emails") if "cpuc" in m["From"]][0]
    filings = cpuc_fpss.parse_fpss(msg, config)
    by_docket = {}
    for f in filings:
        by_docket.setdefault(f.docket_id, []).append(f)
    assert set(by_docket) == {"A.24-11-007", "R.26-04-009"}  # unwatched R1311005 dropped
    ruling = next(f for f in filings if f.doc_type == "Ruling")
    assert ruling.filed_by == "ALJ/EXAMPLE/CPUC"
    assert ruling.filed_date == "2026-11-17"
    assert ruling.title == "Ruling filed by ALJ/EXAMPLE/CPUC on 11/17/2026"
    assert ruling.url.endswith("999001001.PDF")


def test_acc_parser(config):
    msg = [m for m in mailbox.load_eml_dir(FIX / "emails") if "azcc" in m["From"]][0]
    filings = acc_email.parse_acc(msg, config)
    assert len(filings) == 1  # the efiling 'manage' link is ignored
    f = filings[0]
    assert f.docket_id == "E-01345A-25-0105"
    assert f.filed_by == "EXAMPLE PARTY"
    assert f.doc_type == "Brief"
    assert f.filed_date == "2026-11-18"
    assert "Post-Hearing Brief" in f.title


def test_federal_register_window(config):
    payload = json.loads((FIX / "federal_register.json").read_text())
    d = config.docket("RM26-4-000")
    got = federal_register.parse_results(payload, d, since=date(2026, 11, 16))
    assert len(got) == 1 and got[0].filed_by == "Federal Energy Regulatory Commission"
    assert got[0].excerpt.startswith("Synthetic")


def test_news_parser_strips_outlet(config):
    d = config.docket("A.24-11-007")
    got = news.parse_feed((FIX / "news.xml").read_text(), d, since=date(2026, 11, 16))
    assert len(got) == 1
    assert got[0].title == "Example headline about PG&E Rule 30"
    assert got[0].outlet == "Example Outlet" and got[0].is_press


def test_store_dedupes(tmp_path):
    s = Store(tmp_path / "f.jsonl")
    f = Filing(commission="CPUC", docket_id="A.24-11-007", title="x", url="https://a/b.pdf?x=1", source="manual")
    assert len(s.add_new([f], date(2026, 11, 22))) == 1
    dup = Filing(commission="CPUC", docket_id="A.24-11-007", title="x", url="https://a/b.pdf?x=2", source="manual")
    assert s.add_new([dup], date(2026, 11, 22)) == []
    s.save()
    assert len(Store(tmp_path / "f.jsonl")) == 1


class FakeClient:
    """Stands in for anthropic.Anthropic in tests."""

    class _Messages:
        def __init__(self, outer):
            self.outer = outer

        def create(self, **kw):
            self.outer.prompts.append(kw["messages"][0]["content"])
            text = self.outer.replies.pop(0)
            return type("R", (), {"content": [type("B", (), {"text": text})()]})()

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []
        self.messages = self._Messages(self)


def test_summarizer_llm_path(config):
    reply = json.dumps({
        "what_it_says": "The ruling sets a new schedule — briefs due in January.",
        "why_it_matters": "Pushes a final decision into spring.",
        "materiality": "high",
        "key_dates": [{"date": "2027-01-15", "event": "Opening briefs due"}, {"date": "soon", "event": "bad"}],
    })
    client = FakeClient([reply])
    s = Summarizer(config, client=client)
    f = Filing(commission="CPUC", docket_id="A.24-11-007", title="Ruling", url="u", source="cpuc_fpss")
    s.summarize(f, config.docket("A.24-11-007"), "document text")
    assert f.materiality == "high"
    assert "—" not in f.what_it_says
    assert f.key_dates == [KeyDate("2027-01-15", "Opening briefs due")]


def test_procedural_skips_llm(config):
    client = FakeClient([])
    s = Summarizer(config, client=client)
    f = Filing(commission="CPUC", docket_id="A.24-11-007", title="Certificate Of Service filed by X",
               url="u", source="cpuc_fpss")
    s.summarize(f, config.docket("A.24-11-007"), "")
    assert f.materiality == "low" and s.calls == 0


def test_full_offline_run(config, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "DIGEST_DIR", tmp_path / "digests")
    store = Store(tmp_path / "filings.jsonl")
    opts = pipeline.RunOptions(end=date(2026, 11, 22), eml_dir=FIX / "emails", use_llm=False,
                               fetch_docs=False, news=False, federal_register=False)
    result = pipeline.run(config, opts, store=store)
    md = result.digest.markdown
    assert len(result.new) == 4
    assert "# Week of Nov 22, 2026" in md
    assert "## A.24-11-007" in md and "## E-01345A-25-0105" in md
    assert "*Procedural (1):*" in md
    assert "## No new filings found" in md
    assert "| CPUC subscription emails | ok | 3 |" in md
    assert result.digest.path.exists()

    # second run over the same inbox adds nothing new
    again = pipeline.run(config, opts, store=store)
    assert again.new == []

    out = build_site(config, store, tmp_path / "digests", tmp_path / "_site")
    index = (out / "index.html").read_text()
    assert "Week of Nov 22, 2026" in index and "<svg" in index
    assert (out / "dockets" / "a2411007.html").exists()
    assert (out / "feed.xml").read_text().startswith("<?xml")


def test_upcoming_dates_only_future(config):
    f = Filing(commission="ACC", docket_id="E-01933A-25-0103", title="t", url="u", source="manual",
               first_seen="2026-11-20", materiality="high", what_it_says="x",
               key_dates=[KeyDate("2026-12-01", "New rates"), KeyDate("2026-11-01", "Past")])
    dg = build(config, [f], [f], date(2026, 11, 16), date(2026, 11, 22), "bl")
    assert "Dec 1, 2026:** New rates" in dg.markdown and "Past" not in dg.markdown


def test_chart_counts_by_week():
    fs = [Filing(commission="ACC", docket_id="x", title=str(i), url=f"u{i}", source="manual",
                 filed_date="2026-11-18") for i in range(3)]
    svg = activity_chart(fs, date(2026, 11, 22))
    assert "ACC: 3 in week ending Nov 22, 2026" in svg
