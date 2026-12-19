"""Detective: compare a new claim with its receipts and decide what to flag.

All decisions here are plain code. The LLM never decides whether two numbers
disagree, so a flag can always be explained line by line - and every flag
carries the receipt (quote + date) that triggered it. No receipt, no flag.
"""

from __future__ import annotations

from collections import Counter
from datetime import date

from .models import (
    COFOUNDER_STATUS_RANK,
    CUSTOMER_STATUS_RANK,
    LABELS,
    Claim,
    Feedback,
    Flag,
    FlagState,
    Severity,
)
from .normalize import show

# How much a number may move before it counts as "a different story".
DROP_TOLERANCE = {
    "monthly_revenue": 0.07,
    "active_customers": 0.10,
    "team_size": 0.10,
    "funding_raised_total": 0.02,
}
# Monthly-equivalent growth above this looks too good to be true.
IMPLAUSIBLE_GROWTH = {"monthly_revenue": 0.80, "active_customers": 0.80}
RUNWAY_SLACK_MONTHS = 3.0


def months_between(a: str, b: str) -> float:
    return max((date.fromisoformat(b) - date.fromisoformat(a)).days / 30.44, 0.0)


def _pct(a: float, b: float) -> str:
    return f"{(b - a) / a * 100:+.0f}%"


class Detective:
    def check(
        self,
        claim: Claim,
        past: list[Claim],
        feedback: list[Feedback],
        focus: Counter,
        related: dict[str, list[Claim]] | None = None,
    ) -> list[Flag]:
        """`past` = this founder's earlier claims about the same fact (oldest first).
        `related` = earlier claims about other metrics of the same company (runway check)."""
        related = related or {}
        if not past:
            return []
        flags = self._rules(claim, past, related)
        if not flags:
            latest = past[-1]
            flags = [Flag(
                kind="consistent",
                severity=Severity.INFO,
                title=f"{LABELS[claim.metric]} is consistent",
                detail=self._consistent_detail(claim, latest),
                claim=claim,
                receipts=[latest],
                state=FlagState.CONSISTENT,
            )]
        for f in flags:
            if f.state == FlagState.OPEN:
                self._apply_learning(f, feedback, focus)
        return flags

    # ------------------------------------------------------------------ rules
    def _rules(self, c: Claim, past: list[Claim], related: dict[str, list[Claim]]) -> list[Flag]:
        m = c.metric
        if m == "named_customer":
            return self._status_change(c, past, CUSTOMER_STATUS_RANK, "customer_downgraded")
        if m == "cofounder":
            return self._status_change(c, past, COFOUNDER_STATUS_RANK, "cofounder_role_changed")
        if c.value is None:
            return []
        numeric = [p for p in past if p.value is not None]
        if not numeric:
            return []
        latest = numeric[-1]
        peak = max(numeric, key=lambda p: p.value)
        flags: list[Flag] = []

        if m in DROP_TOLERANCE and c.value < latest.value * (1 - DROP_TOLERANCE[m]):
            kind = {
                "monthly_revenue": "revenue_dropped",
                "active_customers": "customers_dropped",
                "team_size": "team_shrank",
                "funding_raised_total": "funding_restated",
            }[m]
            severity = Severity.MEDIUM if m == "team_size" else Severity.HIGH
            receipts = [latest] if peak is latest else [latest, peak]
            unit_note = ""
            if c.period and "annual" in c.period:
                unit_note = f' Stated as "{c.value_text}", which is {show(m, c.value)} a month.'
            if m == "funding_raised_total":
                detail = (f"Total capital raised can only go up, but it went from {show(m, latest.value)} "
                          f"to {show(m, c.value)}.")
                question = "Which number is right, and why did the total raised change?"
            else:
                detail = (f"{LABELS[m]} went from {show(m, latest.value)} on {latest.said_on} to "
                          f"{show(m, c.value)} now ({_pct(latest.value, c.value)}).{unit_note}")
                if peak is not latest:
                    detail += f" Peak claimed: {show(m, peak.value)} on {peak.said_on}."
                question = f"What happened to {LABELS[m].lower()} since {latest.said_on}?"
            flags.append(Flag(kind, severity, f"{LABELS[m]} went down", detail, c, receipts, question=question))

        if m in IMPLAUSIBLE_GROWTH and c.value > latest.value:
            months = max(months_between(latest.said_on, c.said_on), 0.5)
            monthly = (c.value / latest.value) ** (1 / months) - 1
            if monthly > IMPLAUSIBLE_GROWTH[m]:
                flags.append(Flag(
                    "growth_implausible", Severity.MEDIUM, f"{LABELS[m]} grew unusually fast",
                    f"{show(m, latest.value)} → {show(m, c.value)} in {months:.1f} months "
                    f"(≈{monthly * 100:.0f}% a month).",
                    c, [latest], question="Can you share the monthly numbers behind this jump?",
                ))

        if m == "churn_monthly_pct" and c.value >= latest.value * 1.5 and c.value - latest.value >= 2:
            flags.append(Flag(
                "churn_story_changed", Severity.MEDIUM, "Churn story changed",
                f"Monthly churn was {show(m, latest.value)} on {latest.said_on}; now {show(m, c.value)}.",
                c, [latest], question="When did churn change, and which cohorts are leaving?",
            ))

        if m == "runway_months":
            elapsed = months_between(latest.said_on, c.said_on)
            expected = latest.value - elapsed
            raised = related.get("funding_raised_total", [])
            new_money = any(
                later.value and earlier.value and later.value > earlier.value * 1.02
                for earlier, later in zip(raised, raised[1:])
                if later.said_on > latest.said_on
            )
            if c.value > expected + RUNWAY_SLACK_MONTHS and not new_money:
                flags.append(Flag(
                    "runway_inconsistent", Severity.HIGH, "Runway doesn't add up",
                    f"On {latest.said_on} runway was {show(m, latest.value)}. {elapsed:.1f} months later "
                    f"it should be about {expected:.0f} months, but it is now {show(m, c.value)} "
                    "with no new money raised.",
                    c, [latest] + raised[-1:],
                    question="Walk me through current cash in bank and monthly burn.",
                ))
        return flags

    def _status_change(self, c: Claim, past: list[Claim], rank: dict[str, int], kind: str) -> list[Flag]:
        best = max(past, key=lambda p: rank.get(p.status or "", -1))
        latest = past[-1]
        if c.status is None or rank.get(c.status, -1) >= rank.get(latest.status or "", -1):
            return []
        receipts = [latest] if best is latest else [best, latest]
        if kind == "customer_downgraded":
            title = f"{c.subject}: '{best.status}' became '{c.status}'"
            detail = (f"On {best.said_on} {c.subject} was described as {best.status}. "
                      f"Today it is '{c.value_text}'.")
            question = f"Is {c.subject} paying you today? Can we speak to them?"
        else:
            title = f"Co-founder {c.subject}: '{latest.status}' became '{c.status}'"
            detail = (f"On {latest.said_on} {c.subject} was {latest.status} in the company. "
                      f"Today: '{c.value_text}'.")
            question = f"Why did {c.subject}'s role change, and what is their equity and vesting status?"
        return [Flag(kind, Severity.HIGH, title, detail, c, receipts, question=question)]

    @staticmethod
    def _consistent_detail(c: Claim, latest: Claim) -> str:
        if c.metric in ("named_customer", "cofounder"):
            return f"Same as {latest.said_on}: {latest.status}."
        return f"{show(c.metric, latest.value)} on {latest.said_on} → {show(c.metric, c.value)} now."

    # -------------------------------------------------------------- learning
    def _apply_learning(self, f: Flag, feedback: list[Feedback], focus: Counter) -> None:
        """Use the analyst's past verdicts (recalled from Hindsight) to adjust a flag."""
        same = [fb for fb in feedback if fb.flag_kind == f.kind]
        for fb in sorted(same, key=lambda x: x.given_on, reverse=True):
            if fb.verdict in ("explained", "noise"):
                not_worse = (
                    fb.flagged_value is None or f.claim.value is None
                    or f.claim.value >= fb.flagged_value * 0.95
                )
                if not_worse:
                    f.state = FlagState.SUPPRESSED
                    label = "explained" if fb.verdict == "explained" else "a false alarm"
                    f.memory_note = (f"Not raised again: you marked this as {label} on {fb.given_on}"
                                     + (f' ("{fb.note}")' if fb.note else "") + ".")
                    return
                f.memory_note = (f"You accepted an explanation on {fb.given_on}, but it got worse since "
                                 f"({show(f.claim.metric, fb.flagged_value)} → {show(f.claim.metric, f.claim.value)}).")
                f.severity = Severity.HIGH
                return
            if fb.verdict == "real":
                f.memory_note = f"This already happened once and you confirmed it was real ({fb.given_on})."
                f.severity = Severity.HIGH
                return
        if focus.get(f.claim.metric, 0) >= 1 and f.severity == Severity.MEDIUM:
            f.severity = Severity.HIGH
            f.memory_note = (f"Raised to high: you confirmed {focus[f.claim.metric]} earlier "
                             f"{LABELS[f.claim.metric].lower()} alert(s) as real problems.")


def cross_company_flag(c: Claim, others: list[Claim]) -> Flag | None:
    """The same customer is claimed as paying by other startups in the pipeline.

    `others` = every earlier claim by other companies about this customer.
    Shows who still claims it, and who already walked the claim back.
    """
    if c.metric != "named_customer" or c.status != "paying":
        return None
    by_company: dict[str, list[Claim]] = {}
    for o in sorted(others, key=lambda o: o.said_on):
        by_company.setdefault(o.company, []).append(o)
    ever_paying = {co: hist for co, hist in by_company.items() if any(h.status == "paying" for h in hist)}
    if not ever_paying:
        return None
    lines, receipts = [], []
    for co, hist in sorted(ever_paying.items()):
        first_paying = next(h for h in hist if h.status == "paying")
        latest = hist[-1]
        receipts.append(first_paying)
        if latest.status == "paying":
            lines.append(f"{co} says paying (since {first_paying.said_on})")
        else:
            receipts.append(latest)
            lines.append(f"{co} said paying on {first_paying.said_on}, but by {latest.said_on} it was '{latest.status}'")
    walked_back = sum(1 for hist in ever_paying.values() if hist[-1].status != "paying")
    severity = Severity.MEDIUM if walked_back else Severity.INFO
    detail = "; ".join(lines) + "."
    if walked_back:
        detail += f" At least one startup has already walked this logo back. Verify {c.subject} directly."
    else:
        detail += f" One reference call to {c.subject} can verify all of them."
    return Flag(
        "shared_customer", severity,
        f"{c.subject} is also claimed by {len(ever_paying)} other startup(s)",
        detail, c, receipts, question=f"Can we get a reference from your contact at {c.subject}?",
    )
