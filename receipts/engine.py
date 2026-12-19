"""Receipts engine: Listener -> Detective -> Scribe, wired to Hindsight memory.

    meeting ──extract──► claims ──recall receipts──► Detective ──► flags
                                         ▲                          │
                                         └────── retain ◄───────────┘
    analyst verdict ──retain──► ledger + directive ──► future flags change
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date

from .detective import Detective, cross_company_flag
from .extract import Extractor, Meeting
from .ledger import Ledger, MemoryOp
from .llm import LLM, LLMError
from .memory import Memory
from .models import LABELS, Claim, Feedback, Flag, FlagState, Severity, slug
from .normalize import show

_ORDER = {
    (FlagState.OPEN, Severity.HIGH): 0,
    (FlagState.OPEN, Severity.MEDIUM): 1,
    (FlagState.OPEN, Severity.INFO): 2,
    (FlagState.SUPPRESSED, Severity.HIGH): 3,
    (FlagState.SUPPRESSED, Severity.MEDIUM): 3,
    (FlagState.SUPPRESSED, Severity.INFO): 3,
}


@dataclass
class Report:
    meeting: Meeting
    claims: list[Claim]
    flags: list[Flag]
    memory_on: bool
    extractor: str
    ops: list[MemoryOp] = field(default_factory=list)
    seconds: float = 0.0
    summary: str = ""

    @property
    def open_flags(self) -> list[Flag]:
        return [f for f in self.flags if f.state == FlagState.OPEN and f.severity != Severity.INFO]

    @property
    def insights(self) -> list[Flag]:
        return [f for f in self.flags if f.state == FlagState.OPEN and f.severity == Severity.INFO]

    @property
    def suppressed(self) -> list[Flag]:
        return [f for f in self.flags if f.state == FlagState.SUPPRESSED]

    @property
    def consistent(self) -> list[Flag]:
        return [f for f in self.flags if f.state == FlagState.CONSISTENT]


@dataclass
class Trust:
    company: str
    score: int
    grade: str
    open_high: int
    open_medium: int
    explained: int
    confirmed: int


class Receipts:
    def __init__(self, memory: Memory, extractor: Extractor, llm: LLM | None = None, prefix: str = "receipts"):
        self.ledger = Ledger(memory, prefix)
        self.extractor = extractor
        self.llm = llm
        self.detective = Detective()
        # Long-lived workers, so each thread keeps one Hindsight connection for the app's lifetime.
        self.pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="receipts-memory")

    # ------------------------------------------------------------ meetings
    def process(self, meeting: Meeting, memory_on: bool = True, claims: list[Claim] | None = None) -> Report:
        """Check a meeting against memory. `claims` lets a separate Listener agent extract first."""
        t0 = time.perf_counter()
        start_ops = len(self.ledger.trace.ops)
        claims = claims if claims is not None else self.extractor.extract(meeting)
        flags: list[Flag] = []

        if memory_on:
            L = self.ledger
            # Every Hindsight call for one meeting is independent of the others,
            # so they run concurrently: ~20 calls take about as long as the slowest few.
            pool = self.pool
            focus_f = pool.submit(L.analyst_focus)
            fb_f = {m: pool.submit(L.feedback_for, meeting.company, m) for m in {c.metric for c in claims}}
            for c, name in zip(claims, pool.map(
                    lambda c: L.canonical_subject(c) if c.subject else None, claims)):
                if name:
                    c.subject = name
            past_f = [pool.submit(L.past_claims, c) for c in claims]
            related_f = [pool.submit(L.past_claims, replace(c, metric="funding_raised_total", subject=None))
                         if c.metric == "runway_months" else None for c in claims]
            others_f = [pool.submit(L.others_claiming, c) if c.metric == "named_customer" else None
                        for c in claims]
            focus = focus_f.result()
            for c, pf, rf, of in zip(claims, past_f, related_f, others_f):
                related = {"funding_raised_total": rf.result()} if rf else {}
                flags += self.detective.check(c, pf.result(), fb_f[c.metric].result(), focus, related)
                if of:
                    shared = cross_company_flag(c, of.result())
                    if shared:
                        flags.append(shared)
            # Remember after checking, so a meeting is never compared with itself.
            writes = [pool.submit(L.remember_claim, c) for c in claims]
            writes += [pool.submit(L.remember_flag, f) for f in flags]
            writes.append(pool.submit(L.remember_meeting, meeting))
            for w in writes:
                w.result()

        flags.sort(key=lambda f: _ORDER.get((f.state, f.severity), 4))
        report = Report(
            meeting=meeting,
            claims=claims,
            flags=flags,
            memory_on=memory_on,
            extractor=getattr(self.extractor, "name", "extractor"),
            ops=self.ledger.trace.ops[start_ops:],
            seconds=time.perf_counter() - t0,
        )
        report.summary = self._summary(report)
        return report

    def _summary(self, r: Report) -> str:
        if not r.memory_on:
            return self._stateless_view(r)
        n_open, n_sup, n_ok = len(r.open_flags), len(r.suppressed), len(r.consistent)
        n_info = len(r.insights)
        if not any([n_open, n_sup, n_ok, n_info]):
            return (f"First meeting with {r.meeting.company}: {len(r.claims)} claims remembered. "
                    "Nothing to compare against yet.")
        parts = [f"{n_open} change(s) need attention" if n_open else "No unexplained changes"]
        if n_ok:
            parts.append(f"{n_ok} claim(s) match earlier meetings")
        if n_info:
            parts.append(f"{n_info} cross-pipeline insight(s)")
        if n_sup:
            parts.append(f"{n_sup} alert(s) skipped because you already explained them")
        return ". ".join(parts) + "."

    def _stateless_view(self, r: Report) -> str:
        """What a normal, memory-less assistant says about this meeting alone."""
        facts = "; ".join(f"{LABELS[c.metric]}: {c.value_text}" for c in r.claims[:8])
        if self.llm:
            try:
                return self.llm.chat(
                    "You are an investment analyst's assistant. You only see this one meeting.",
                    f"In 2 sentences, assess this startup from the meeting below.\n\n{r.meeting.transcript}",
                    temperature=0.3,
                ).strip()
            except LLMError:
                pass
        return (f"{r.meeting.company} shared {len(r.claims)} metrics ({facts}). "
                "Nothing in this conversation looks inconsistent.")

    # ------------------------------------------------------------ learning
    def give_feedback(self, flag: Flag, verdict: str, note: str = "", today: str | None = None) -> Feedback:
        assert verdict in ("real", "explained", "noise")
        fb = Feedback(
            flag_kind=flag.kind,
            claim_key=flag.claim.key,
            company=flag.claim.company,
            metric=flag.claim.metric,
            verdict=verdict,
            note=note.strip(),
            flagged_value=flag.claim.value,
            given_on=today or flag.claim.said_on or date.today().isoformat(),
        )
        self.ledger.remember_feedback(fb, flag)
        return fb

    # ------------------------------------------------------------ trust
    def trust(self, company: str) -> Trust:
        flags = self.ledger.flags_for(company)
        verdicts = {}
        for fb in self.ledger.all_feedback():
            if slug(fb.company) == slug(company):
                verdicts[(fb.claim_key, fb.flag_kind)] = fb.verdict
        score = 100.0
        high = medium = explained = confirmed = 0
        for f in flags:
            if f.get("severity") == "info" or f.get("flag_kind") == "shared_customer":
                continue
            weight = 12 if f.get("severity") == "high" else 6
            # flag_id = meeting:claimkey:kind
            _, claim_key, kind = f["flag_id"].split(":", 2)
            verdict = verdicts.get((claim_key, kind))
            if verdict == "explained":
                explained += 1
                score -= 2
            elif verdict == "noise":
                continue
            elif verdict == "real":
                confirmed += 1
                score -= weight * 1.5
            else:
                score -= weight
                if weight == 12:
                    high += 1
                else:
                    medium += 1
        score = int(max(0, min(100, round(score))))
        grade = "High" if score >= 85 else "Medium" if score >= 60 else "Low"
        return Trust(company, score, grade, high, medium, explained, confirmed)

    def ask(self, question: str, company: str | None = None) -> str:
        return self.ledger.ask(question, company)

    def timeline(self, company: str, metric: str, subject: str | None = None, until: str = "9999") -> list[Claim]:
        probe = Claim(metric=metric, value_text="", quote="", company=company, founder="", subject=subject,
                      said_on=until)
        return self.ledger.past_claims(probe)


def describe(c: Claim) -> str:
    if c.metric in ("named_customer", "cofounder"):
        return f"{c.subject}: {c.status}"
    return show(c.metric, c.value)
