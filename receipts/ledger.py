"""The claim ledger: everything Receipts knows lives in Hindsight.

Two memory banks per fund:
  <prefix>-ledger  verbatim bank. One memory per claim / flag / analyst verdict,
                   each with structured metadata and tags, so recall returns
                   exact receipts we can compare in code.
  <prefix>-brain   normal Hindsight bank. Full transcripts + analyst notes, so
                   Hindsight builds its entity graph and `reflect` can reason
                   across everything (trust narratives, "ask Receipts").
"""

from __future__ import annotations

import json
import time
from collections import Counter
from dataclasses import asdict, dataclass, field

from .extract import Meeting
from .memory import Memory
from .models import METRICS, Claim, Feedback, Flag, FlagState, slug

LEDGER_MISSION = (
    "Exact ledger of claims startup founders made to an investment analyst, "
    "with the date each was said, plus the analyst's verdicts on flagged changes."
)
BRAIN_MISSION = (
    "Investment diligence memory for a VC analyst. Track what each founder said over time, "
    "how their story changed, which changes were explained, and how reliable each founder is."
)


@dataclass
class MemoryOp:
    op: str  # retain | recall | reflect | directive
    bank: str
    detail: str
    results: int | None = None
    ms: int = 0


@dataclass
class Trace:
    """Every Hindsight call made while processing a meeting, shown in the UI."""

    ops: list[MemoryOp] = field(default_factory=list)

    def add(self, op: MemoryOp):
        self.ops.append(op)

    def count(self, op: str) -> int:
        return sum(1 for o in self.ops if o.op == op)


class Ledger:
    def __init__(self, memory: Memory, prefix: str = "receipts"):
        self.memory = memory
        self.ledger_bank = f"{prefix}-ledger"
        self.brain_bank = f"{prefix}-brain"
        self.trace = Trace()
        memory.ensure_bank(self.ledger_bank, mission=LEDGER_MISSION, verbatim=True)
        memory.ensure_bank(self.brain_bank, mission=BRAIN_MISSION, verbatim=False)

    # ---- tracing helpers -------------------------------------------------
    def _timed(self, op: str, bank: str, detail: str, fn):
        t0 = time.perf_counter()
        result = fn()
        n = len(result) if isinstance(result, list) else None
        self.trace.add(MemoryOp(op, bank, detail, n, int((time.perf_counter() - t0) * 1000)))
        return result

    # ---- claims ----------------------------------------------------------
    @staticmethod
    def _claim_tags(c: Claim) -> list[str]:
        tags = ["kind:claim", f"company:{slug(c.company)}", f"metric:{c.metric}"]
        if c.subject:
            tags.append(f"subject:{slug(c.subject)}")
        return tags

    def remember_claim(self, c: Claim) -> None:
        entities = [{"text": c.company, "type": "ORGANIZATION"}, {"text": c.founder, "type": "PERSON"}]
        if c.subject:
            entities.append({"text": c.subject, "type": "ORGANIZATION" if c.metric == "named_customer" else "PERSON"})
        self._timed("retain", self.ledger_bank, c.sentence(), lambda: self.memory.retain(
            self.ledger_bank,
            c.sentence(),
            timestamp=f"{c.said_on}T12:00:00Z",
            metadata={"kind": "claim", "claim": c.to_json()},
            tags=self._claim_tags(c),
            entities=entities,
            document_id=f"claim:{c.meeting_id}:{c.key}",
        ))

    def _claims_from(self, recalled) -> list[Claim]:
        out, seen = [], set()
        for r in recalled:
            raw = r.metadata.get("claim")
            if not raw:
                continue
            try:
                c = Claim.from_json(raw)
            except (ValueError, TypeError):
                continue
            ident = (c.meeting_id, c.key, c.value, c.status)
            if ident not in seen:
                seen.add(ident)
                out.append(c)
        return sorted(out, key=lambda c: c.said_on)

    def past_claims(self, c: Claim) -> list[Claim]:
        """Everything this founder said before about the same fact, oldest first."""
        what = METRICS[c.metric] + (f" {c.subject}" if c.subject else "")
        query = f"What did {c.founder} of {c.company} say about {what}?"
        recalled = self._timed("recall", self.ledger_bank, query, lambda: self.memory.recall(
            self.ledger_bank, query, tags=self._claim_tags(c), match_all=True))
        return [p for p in self._claims_from(recalled) if p.said_on < c.said_on and p.key == c.key]

    def canonical_subject(self, c: Claim) -> str:
        """Map "Arjun" -> "Arjun Nair", "Blinkmart" -> "BlinkMart" using names already in memory."""
        query = f"{c.company} {METRICS[c.metric]} {c.subject}"
        tags = ["kind:claim", f"metric:{c.metric}"]
        if c.metric == "cofounder":
            tags.append(f"company:{slug(c.company)}")
        recalled = self._timed("recall", self.ledger_bank, query,
                               lambda: self.memory.recall(self.ledger_bank, query, tags=tags, match_all=True))
        new = slug(c.subject or "")
        known = {p.subject for p in self._claims_from(recalled) if p.subject}
        for name in sorted(known, key=len, reverse=True):
            old = slug(name)
            if old == new or old.startswith(new + "-") or new.startswith(old + "-"):
                return name
        return c.subject or ""

    def others_claiming(self, c: Claim) -> list[Claim]:
        """Other companies that named the same customer (entity across the pipeline)."""
        query = f"Which startups claimed {c.subject} as a customer?"
        recalled = self._timed("recall", self.ledger_bank, query, lambda: self.memory.recall(
            self.ledger_bank, query,
            tags=["kind:claim", "metric:named_customer", f"subject:{slug(c.subject or '')}"], match_all=True))
        return [p for p in self._claims_from(recalled)
                if p.said_on <= c.said_on and slug(p.company) != slug(c.company)]

    # ---- flags & verdicts ------------------------------------------------
    def remember_flag(self, f: Flag) -> None:
        if f.state != FlagState.OPEN:
            return
        text = f"Receipts flagged {f.claim.company} on {f.claim.said_on}: {f.title}. {f.detail}"
        self._timed("retain", self.ledger_bank, text, lambda: self.memory.retain(
            self.ledger_bank, text,
            timestamp=f"{f.claim.said_on}T12:00:00Z",
            metadata={"kind": "flag", "flag_id": f.id, "severity": f.severity.value, "flag_kind": f.kind,
                      "company": f.claim.company, "metric": f.claim.metric, "said_on": f.claim.said_on},
            tags=["kind:flag", f"company:{slug(f.claim.company)}", f"metric:{f.claim.metric}"],
            document_id=f"flag:{f.id}",
        ))

    def flags_for(self, company: str) -> list[dict[str, str]]:
        query = f"Red flags raised about {company}"
        recalled = self._timed("recall", self.ledger_bank, query, lambda: self.memory.recall(
            self.ledger_bank, query, tags=["kind:flag", f"company:{slug(company)}"], match_all=True))
        by_id = {r.metadata["flag_id"]: r.metadata for r in recalled if r.metadata.get("flag_id")}
        return list(by_id.values())

    def remember_feedback(self, fb: Feedback, flag: Flag) -> None:
        verdict_words = {"real": "a real red flag", "explained": "explained", "noise": "a false alarm"}[fb.verdict]
        text = (f"On {fb.given_on} the analyst marked the '{flag.title}' alert for {fb.company} as "
                f"{verdict_words}." + (f" Analyst note: {fb.note}" if fb.note else ""))
        tags = ["kind:feedback", f"company:{slug(fb.company)}", f"metric:{fb.metric}", f"verdict:{fb.verdict}"]
        self._timed("retain", self.ledger_bank, text, lambda: self.memory.retain(
            self.ledger_bank, text, timestamp=f"{fb.given_on}T18:00:00Z",
            metadata={"kind": "feedback", "feedback": json.dumps(asdict(fb), ensure_ascii=False), "flag_id": flag.id},
            tags=tags, document_id=f"feedback:{flag.id}",
        ))
        # Also teach the reasoning bank, so reflect() answers take it into account.
        self._timed("retain", self.brain_bank, text, lambda: self.memory.retain(
            self.brain_bank, text, timestamp=f"{fb.given_on}T18:00:00Z",
            tags=[f"company:{slug(fb.company)}"], document_id=f"feedback:{flag.id}",
        ))
        if fb.verdict == "explained":
            directive = (f"When judging {fb.company}'s reliability, treat the change in "
                         f"{METRICS[fb.metric].lower()} flagged on {flag.claim.said_on} as explained: {fb.note}")
            self._timed("directive", self.brain_bank, directive,
                        lambda: self.memory.add_directive(self.brain_bank, f"explained-{flag.id}", directive))

    def feedback_for(self, company: str, metric: str) -> list[Feedback]:
        query = f"Analyst verdicts on {company} {METRICS[metric]}"
        recalled = self._timed("recall", self.ledger_bank, query, lambda: self.memory.recall(
            self.ledger_bank, query,
            tags=["kind:feedback", f"company:{slug(company)}", f"metric:{metric}"], match_all=True))
        return self._feedback_from(recalled)

    def all_feedback(self) -> list[Feedback]:
        query = "Which alerts did the analyst confirm as real red flags?"
        recalled = self._timed("recall", self.ledger_bank, query, lambda: self.memory.recall(
            self.ledger_bank, query, tags=["kind:feedback"], match_all=True))
        return self._feedback_from(recalled)

    @staticmethod
    def _feedback_from(recalled) -> list[Feedback]:
        out, seen = [], set()
        for r in recalled:
            raw = r.metadata.get("feedback")
            if not raw:
                continue
            fb = Feedback(**json.loads(raw))
            ident = (fb.claim_key, fb.flag_kind, fb.given_on, fb.verdict)
            if ident not in seen:
                seen.add(ident)
                out.append(fb)
        return out

    def analyst_focus(self) -> Counter:
        """Metrics the analyst keeps confirming as real problems -> what they care about."""
        return Counter(fb.metric for fb in self.all_feedback() if fb.verdict == "real")

    # ---- meetings & reasoning -------------------------------------------
    def remember_meeting(self, m: Meeting) -> None:
        content = f"{m.title} with {m.founder} ({m.company}) on {m.date}.\n\n{m.transcript}"
        self._timed("retain", self.brain_bank, f"{m.title}: {m.company} ({m.date})", lambda: self.memory.retain(
            self.brain_bank, content, timestamp=f"{m.date}T12:00:00Z",
            tags=[f"company:{slug(m.company)}", "kind:meeting"],
            entities=[{"text": m.company, "type": "ORGANIZATION"}, {"text": m.founder, "type": "PERSON"}],
            document_id=f"meeting:{m.meeting_id}",
        ))

    def ask(self, question: str, company: str | None = None) -> str:
        tags = [f"company:{slug(company)}"] if company else None
        return self._timed("reflect", self.brain_bank, question,
                           lambda: self.memory.reflect(self.brain_bank, question, tags=tags))

    def reset(self) -> None:
        self.memory.reset(self.ledger_bank)
        self.memory.reset(self.brain_bank)
        self.memory.ensure_bank(self.ledger_bank, mission=LEDGER_MISSION, verbatim=True)
        self.memory.ensure_bank(self.brain_bank, mission=BRAIN_MISSION, verbatim=False)
