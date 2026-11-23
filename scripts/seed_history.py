"""One-time backfill: load the filings tracked by hand before the automation started.

These come from the manually researched digests of Nov 15 and Nov 22, 2026. Every item
links to the document or article it came from. Run once, then rebuild those two digests:

    python scripts/seed_history.py
    python -m docketwatch digest --end 2026-11-15 --days 22 --note "Backfilled from manual research." --bottom-line "..."
    python -m docketwatch digest --end 2026-11-22 --days 7  --note "Backfilled from manual research." --bottom-line "..."
"""

from datetime import date

from docketwatch.models import Filing, KeyDate
from docketwatch.pipeline import STORE_PATH
from docketwatch.store import Store

WEEK1 = "2026-11-15"
WEEK2 = "2026-11-22"

SEED = [
    # ---- Week ending Nov 15 ---------------------------------------------------
    Filing(
        commission="CPUC", docket_id="AL-7785-E", source="manual", first_seen=WEEK1,
        title="Revised Draft Resolution E-5455 (PG&E and Google, 250 MW San Jose)",
        url="https://docs.cpuc.ca.gov/PublishedDocs/Published/G000/M627/K943/627943892.PDF",
        filed_date="2026-11-03", doc_type="Draft Resolution", filed_by="CPUC Energy Division",
        what_it_says=("Approves the Google transmission-level service agreement with changes. Google must post a "
                      "refundable advance of $600,000 per MW of requested capacity for broader network upgrades "
                      "(about $150 million at 250 MW), which PG&E can true up to the Rule 30 outcome. Refunds are "
                      "capped each year at 100% of the transmission revenue PG&E collects from Google, and the "
                      "refund window grows from 10 to 15 years."),
        why_it_matters=("This is the CPUC's working template while Rule 30 is unresolved: large cash up front, "
                        "repaid only as the load arrives and pays bills, which rewards a firm, fast ramp."),
        materiality="high",
    ),
    Filing(
        commission="CPUC", docket_id="A.24-11-007", source="manual", first_seen=WEEK1,
        title="Cal Advocates response opposing PG&E's motion to pause Rule 30",
        url="https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M624/K555/624555938.PDF",
        filed_date="2026-10-20", doc_type="Response", filed_by="Public Advocates Office",
        what_it_says=("Opposes PG&E's Oct 5 motion to pause Rule 30 until its FERC transmission tariff is final. "
                      "Asks the Commission to require refundable advances, minimum demand charges, minimum "
                      "contract terms and exit fees for large loads."),
        why_it_matters="A pause would leave data center deals on one-off resolutions like E-5455 for longer.",
        materiality="medium",
    ),
    Filing(
        commission="CPUC", docket_id="R.26-04-009", source="manual", first_seen=WEEK1,
        title="Proposed decision extending the Energy Division rate design consultant contract",
        url="http://docs.cpuc.ca.gov/SearchRes.aspx?docformat=ALL&docid=623963783",
        doc_type="Proposed Decision", filed_by="CPUC",
        what_it_says=("PG&E, SCE and SDG&E could recover up to $700,000 from ratepayers for rate design and bill "
                      "impact analysis. It sets no tariff terms. The Sept 22 scoping memo still targets a staff "
                      "data center tariff proposal in Q1 2027 and a proposed decision in Q2 2027."),
        why_it_matters="It funds the analysis behind the staff proposal; the data center tariff schedule has not slipped.",
        materiality="medium",
    ),
    Filing(
        commission="ACC", docket_id="E-01933A-25-0103", source="manual", first_seen=WEEK1,
        title="RUCO comments on the ALJ's recommended opinion and order",
        url="https://docket.images.azcc.gov/E000055364.pdf?i=1793395012604",
        filed_date="2026-10-30", doc_type="Comments", filed_by="RUCO",
        what_it_says=("RUCO wants a 9.2% return on equity, or 9.0% if the annual rate adjustment mechanism is "
                      "approved, and calls TEP's rate case expense of more than $1 million excessive. Press "
                      "coverage of the recommended order does not mention data centers or Project Blue."),
        why_it_matters="Watch for floor amendments on large-load costs at the Nov 17 vote.",
        materiality="medium",
        key_dates=[KeyDate("2026-11-17", "ACC special open meeting votes on the TEP rate case")],
    ),
    # ---- Week ending Nov 22 ---------------------------------------------------
    Filing(
        commission="FERC", docket_id="EL26-71-000", source="manual", first_seen=WEEK2,
        title="CAISO large-load tariff amendment and show cause response (ER27-532)",
        url="https://www.caiso.com/documents/nov-16-2026-tariff-amendment-large-loads-er27-532.pdf",
        filed_date="2026-11-16", doc_type="Tariff Amendment", filed_by="CAISO",
        what_it_says=("Sets the large-load line at 50 MW at one site, with utilities running studies on a 60 to "
                      "90 day target. A new Flexible Interim Load Interconnection option lets a load energize "
                      "before network upgrades finish, under project-specific limits and a 20 MW per minute ramp "
                      "limit. Cost allocation, deposits and security stay with each utility's tariff."),
        why_it_matters=("The first written path in California to power before upgrades, so developers who can "
                        "accept curtailment may energize years sooner."),
        materiality="high",
        key_dates=[KeyDate("2026-12-07", "Comments due on several Nov 16 large-load filings at FERC"),
                   KeyDate("2027-02-16", "CAISO's requested start date for its large-load tariff")],
    ),
    Filing(
        commission="CPUC", docket_id="AL-7785-E", source="news", first_seen=WEEK2,
        title="Energy Regulatory Updates, November 18, 2026", outlet="Stoel Rives",
        url="https://www.stoel.com/insights/reports/energy-regulatory-updates/november-18-2026",
        filed_date="2026-11-18",
        key_dates=[KeyDate("2027-01-14", "CPUC voting meeting; Res. E-5455 (Google, San Jose) held to this date")],
    ),
    Filing(
        commission="ACC", docket_id="E-01933A-25-0103", source="news", first_seen=WEEK2,
        title="Corporation Commission approves rate increase for Tucson Electric Power customers", outlet="KJZZ",
        url="https://www.kjzz.org/business/2026-11-18/corporation-commission-approves-rate-increase-for-tucson-electric-power-customers",
        filed_date="2026-11-18",
        key_dates=[KeyDate("2026-12-01", "New TEP rates take effect")],
    ),
    Filing(
        commission="ACC", docket_id="E-01933A-25-0103", source="news", first_seen=WEEK2,
        title="TEP customers pay more after ACC approves rate increase", outlet="KOLD",
        url="https://kold.com/2026/11/18/tep-customers-pay-more-after-acc-approves-rate-increase",
        filed_date="2026-11-18",
    ),
]


def main() -> None:
    store = Store(STORE_PATH)
    added = store.add_new(SEED, today=date.fromisoformat(WEEK2))
    store.save()
    print(f"Added {len(added)} seed items; store now holds {len(store)}.")


if __name__ == "__main__":
    main()
