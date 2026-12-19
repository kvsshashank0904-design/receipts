"""End-to-end and unit tests. Run:  python -m pytest -q

They use LocalMemory + the reviewed extractions, so they need no network.
"""

from __future__ import annotations

import pytest

from receipts.config import DATA, bundled_meetings
from receipts.engine import Receipts
from receipts.extract import CachedExtractor, Meeting, RuleExtractor, SmartExtractor
from receipts.memory import LocalMemory
from receipts.models import Claim, FlagState, Severity
from receipts.normalize import normalise, parse_number


def make() -> Receipts:
    return Receipts(LocalMemory(), SmartExtractor(None, CachedExtractor(DATA / "claims_gold.json"), True))


def run_until(r: Receipts, until: str):
    reports = {}
    for m in bundled_meetings():
        if m.date <= until:
            reports[m.meeting_id] = r.process(m)
    return reports


def kinds(report):
    return {f.kind for f in report.open_flags}


# ---------------------------------------------------------------- normalise
@pytest.mark.parametrize("text,expected", [
    ("₹22 lakh", 22e5), ("40L MRR", 40e5), ("₹4.2 crore ARR", 4.2e7), ("1,200 stores", 1200),
    ("under 2%", 2), ("$500k", 5e5), ("18 months", 18), ("₹3 Cr", 3e7),
])
def test_parse_number(text, expected):
    assert parse_number(text) == pytest.approx(expected)


def test_arr_becomes_monthly():
    c = normalise(Claim(metric="monthly_revenue", value_text="₹4.2 crore ARR", quote="", period="annual"))
    assert c.value == pytest.approx(35e5)


def test_usd_is_converted():
    c = normalise(Claim(metric="funding_raised_total", value_text="$1 million", quote=""))
    assert c.value == pytest.approx(85e6)


# ---------------------------------------------------------------- memory off
def test_memory_off_catches_nothing():
    r = make()
    run_until(r, "2026-03-31")
    april = next(m for m in bundled_meetings() if m.meeting_id == "2026-04-08_kirana-cloud")
    rep = r.process(april, memory_on=False)
    assert rep.flags == [] and rep.ops == []
    assert "inconsistent" in rep.summary.lower()


# ---------------------------------------------------------------- detective
def test_first_meeting_has_nothing_to_compare():
    rep = make().process(bundled_meetings()[0])
    assert rep.flags == []


def test_all_planted_contradictions_are_caught():
    reps = run_until(make(), "2026-12-31")
    assert kinds(reps["2026-03-03_kirana-cloud"]) == {"customer_downgraded"}
    assert kinds(reps["2026-04-08_kirana-cloud"]) == {"revenue_dropped", "cofounder_role_changed", "team_shrank"}
    assert kinds(reps["2026-04-22_mediloop"]) == {"funding_restated", "churn_story_changed"}
    assert {"revenue_dropped", "customer_downgraded", "runway_inconsistent"} <= kinds(reps["2026-05-12_kirana-cloud"])


def test_honest_founder_is_not_flagged():
    reps = run_until(make(), "2026-12-31")
    for mid in ("2026-03-20_greengrid", "2026-05-05_greengrid"):
        assert kinds(reps[mid]) <= {"shared_customer"}


def test_every_flag_has_a_receipt_with_date_and_quote():
    for rep in run_until(make(), "2026-12-31").values():
        for f in rep.flags:
            assert f.receipts, f.title
            assert all(rc.said_on and rc.quote for rc in f.receipts)
            assert all(rc.said_on < f.claim.said_on or f.kind == "shared_customer" for rc in f.receipts)


def test_arr_trick_is_detected_with_unit_note():
    reps = run_until(make(), "2026-04-08")
    flag = next(f for f in reps["2026-04-08_kirana-cloud"].flags if f.kind == "revenue_dropped")
    assert "₹4.2 crore ARR" in flag.detail and "₹35.0 L" in flag.detail


def test_cross_company_customer_insight():
    reps = run_until(make(), "2026-03-20")
    flag = next(f for f in reps["2026-03-20_greengrid"].flags if f.kind == "shared_customer")
    assert "walked this logo back" in flag.detail and "MediLoop" in flag.detail


# ---------------------------------------------------------------- learning loop
def test_explained_flag_is_not_raised_again():
    r = make()
    reps = run_until(r, "2026-04-08")
    april = reps["2026-04-08_kirana-cloud"]
    team = next(f for f in april.flags if f.kind == "team_shrank")
    r.give_feedback(team, "explained", "Support outsourced to a partner in Indore")
    again = r.process(next(m for m in bundled_meetings() if m.meeting_id == "2026-04-08_kirana-cloud"))
    replay = next(f for f in again.flags if f.kind == "team_shrank")
    assert replay.state == FlagState.SUPPRESSED
    assert "Indore" in replay.memory_note


def test_explained_but_got_worse_is_escalated():
    r = make()
    reps = run_until(r, "2026-04-08")
    rev = next(f for f in reps["2026-04-08_kirana-cloud"].flags if f.kind == "revenue_dropped")
    r.give_feedback(rev, "explained", "ARR excludes a seasonal quarter")
    may = r.process(next(m for m in bundled_meetings() if m.meeting_id == "2026-05-12_kirana-cloud"))
    flag = next(f for f in may.flags if f.kind == "revenue_dropped")
    assert flag.state == FlagState.OPEN and flag.severity == Severity.HIGH
    assert "got worse" in flag.memory_note


def test_confirmed_metric_raises_priority():
    r = make()
    reps = run_until(r, "2026-04-22")
    team = next(f for f in reps["2026-04-08_kirana-cloud"].flags if f.kind == "team_shrank")
    r.give_feedback(team, "real")
    churn = r.process(next(m for m in bundled_meetings() if m.meeting_id == "2026-04-22_mediloop"))
    assert next(f for f in churn.flags if f.kind == "churn_story_changed").severity == Severity.MEDIUM
    # same metric in another company now gets escalated
    live = Meeting("live-x", "GreenGrid Energy", "Ananya Iyer", "2026-06-01", "Live", "ANANYA: We're 9 people now.")
    r.extractor = RuleExtractor()
    flag = next(f for f in r.process(live).flags if f.kind == "team_shrank")
    assert flag.severity == Severity.HIGH and "confirmed" in flag.memory_note


def test_trust_scores_rank_founders():
    r = make()
    run_until(r, "2026-12-31")
    kc, ml, gg = (r.trust(c) for c in ("Kirana Cloud", "MediLoop", "GreenGrid Energy"))
    assert gg.score > ml.score > kc.score
    assert gg.grade == "High" and kc.grade == "Low"


# ---------------------------------------------------------------- live statements
def test_rule_extractor_catches_a_live_lie():
    r = make()
    run_until(r, "2026-05-12")
    r.extractor = RuleExtractor()
    live = Meeting("live-1", "Kirana Cloud", "Rohan Mehta", "2026-06-01", "Live",
                   "ROHAN: We've raised ₹2 crore in total. BlinkMart is a paying customer.")
    rep = r.process(live)
    assert "funding_restated" in kinds(rep)


def test_subject_names_are_canonicalised():
    r = make()
    run_until(r, "2026-03-03")
    r.extractor = RuleExtractor()
    live = Meeting("live-2", "Kirana Cloud", "Rohan Mehta", "2026-06-01", "Live",
                   "ROHAN: Arjun left the company last month.")
    rep = r.process(live)
    flag = next(f for f in rep.flags if f.kind == "cofounder_role_changed")
    assert flag.claim.subject == "Arjun Nair"


def test_transcript_header_parsing():
    m = Meeting.parse("---\ncompany: Acme\nfounder: A B\ndate: 2026-01-01\ntitle: T\n---\nA: hi")
    assert (m.company, m.founder, m.date, m.transcript) == ("Acme", "A B", "2026-01-01", "A: hi")
