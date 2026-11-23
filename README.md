# Large-Load Docket Watch

**A weekly, automated digest of what changed in the rules for powering data centers in Arizona and California.**

It reads every new filing in the Arizona Corporation Commission (ACC), California Public Utilities Commission (CPUC) and FERC dockets that set data center tariffs, summarizes each one in plain language with Claude, and publishes a digest every Sunday evening to a website, an RSS feed and an email.

![Digest site](docs/screenshot.png)

## The question it answers

Data center developers and the energy teams that buy power for them need to know, every week: **did anything change about how fast a large load can get energized, or who pays for the grid upgrades?** That answer is scattered across a dozen dockets, hundreds of filings a month, and two commissions with very different websites. Most filings are procedural. A few change deal economics overnight.

## What it found so far

From the [week of Nov 22, 2026](digests/2026-11-22.md):

> CAISO's Nov 16 answer to FERC would let data centers of 50 MW or more energize early under operating limits while grid upgrades are built, the biggest California speed-to-power change this year. In Arizona, the ACC approved TEP's roughly 10% rate case on Nov 17, and the CPUC held the Google San Jose deal again, now to Jan 14.

From the [week of Nov 15, 2026](digests/2026-11-15.md): the CPUC's revised draft resolution on PG&E's 250 MW Google deal would require a refundable **$600,000 per MW** advance for network upgrades, repaid only as the load arrives and pays bills. That is the working template for California data center deals until Rule 30 is decided.

## How it works

```mermaid
flowchart LR
    A[CPUC Subscription Service emails] --> I[(Dedicated inbox)]
    B[ACC eDocket 'Follow a Docket' emails] --> I
    I -->|IMAP| P[Parse and match to watched dockets]
    F[Federal Register API] --> P
    N[Google News RSS] --> P
    P --> S[(data/filings.jsonl)]
    S -->|new filings| D[Download PDF, extract text]
    D --> C[Claude: what it says, why it matters, materiality, key dates]
    C --> S
    S --> G[Weekly digest .md]
    G --> W[GitHub Pages site + RSS]
    G --> E[Email]
```

A GitHub Action runs the whole pipeline every Sunday evening, commits new filings and the digest back to this repo, and redeploys the site. The history of every filing ever seen is versioned in git.

## Design choices

- **Official notifications instead of scraping.** Both commissions offer free email alerts for new filings in a docket. The tool subscribes a dedicated inbox and reads those emails over IMAP. That respects each site's terms and robots rules, is far more stable than parsing a docket web app, and gets the filing link straight from the commission.
- **Procedural noise is filtered before any API call.** Certificates of service, ex parte notices and appearances are marked low weight and collapsed to a single line, so the summarizer only spends time and tokens on substance.
- **Summaries are structured, not free text.** Claude returns JSON: what the filing says, why it matters for speed to power or deal structure, a materiality rating, and any future dates (hearings, comment deadlines, votes). The ratings decide the order of the digest; the dates feed the "Upcoming dates" list.
- **It shows its own gaps.** Every digest ends with a "How this run went" table: which sources worked, how many items each found, and which documents could not be read (scanned PDFs, for example). A silent failure in a regulatory tracker is worse than no tracker.
- **Press is headline-only.** News items list the outlet, headline and link. The tool does not copy or summarize article text.
- **Runs without the API.** With no `ANTHROPIC_API_KEY` it falls back to metadata-only summaries, so the tests and the site build never depend on a paid service.

## Dockets watched

| Commission | Docket | What it is |
| --- | --- | --- |
| ACC | E-00000A-25-0069 | Generic inquiry into rate classes for data centers and large loads |
| ACC | E-01345A-25-0105 | APS 2025 rate case (Extra High Load Factor rate) |
| ACC | E-01933A-25-0103 | TEP rate case |
| ACC | E-01933A-25-0187 | TEP energy supply agreement for Project Blue (286 MW) |
| CPUC | A.24-11-007 | PG&E Electric Rule 30, transmission-level service for large loads |
| CPUC | R.26-04-009 | Advanced Electric Rate Design (SB 57 data center rates) |
| CPUC | AL 7785-E / Res. E-5455 | PG&E and Google, 250 MW San Jose |
| FERC | RM26-4-000 | Large-load interconnection rulemaking |
| FERC | EL26-71-000 | Show cause order on large-load tariffs |

Adding a docket is one entry in [`config/dockets.yaml`](config/dockets.yaml).

## Run it

```bash
pip install -r requirements.txt
python -m pytest -q                       # offline tests, no credentials needed
python -m docketwatch check               # validate config, show which secrets are set
python -m docketwatch run --site          # collect, summarize, write digest, build _site/
```

To run it on your own schedule with your own inbox, follow [SETUP.md](SETUP.md). Setup takes about 30 minutes, most of it waiting for subscription confirmation emails.

## Repo layout

```
config/dockets.yaml        what to watch and why
docketwatch/sources/       CPUC email, ACC email, Federal Register, press RSS
docketwatch/summarize.py   Claude prompts and the no-API fallback
docketwatch/digest.py      weekly Markdown digest
docketwatch/site.py        static site, chart and RSS feed
data/filings.jsonl         every filing seen, one JSON object per line
digests/                   one Markdown file per week
tests/                     offline tests with synthetic fixtures
```

## Limitations

- The ACC does not document the layout of its follow-a-docket emails, so that parser reads links and nearby text rather than a fixed format. The run report flags any email it could not parse.
- The CPUC only publishes a filing after it is accepted, so items can lag the service date by a few days. Prepared testimony is not published to the website and so does not appear.
- Scanned PDFs without a text layer are summarized from metadata only.
- Summaries can miss nuance. Each one links to the source document; open it before relying on a summary.
- The first two digests were backfilled from manual research done before the automation started, and say so.

## Roadmap

- FERC eLibrary filings for the federal dockets (the Federal Register only carries notices and rules)
- Arizona State Land Department auction notices as an early signal for large-load sites
- A cross-docket view of positions by party on minimum bills, collateral and contract terms

## About

Built by Kevin, an environmental project manager with 16 years in NEPA, CEQA, Clean Water Act and ESA permitting for transmission, solar, storage and data center projects in the western U.S. This project is part of my work toward power procurement and market strategy for large loads.
