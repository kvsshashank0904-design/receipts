"""Core data types shared by every part of Receipts."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from enum import Enum

# The claim types Receipts understands. Keeping this list closed is deliberate:
# the LLM may only extract these, which keeps comparisons deterministic.
METRICS = {
    "monthly_revenue": "Monthly revenue (MRR; ARR is converted)",
    "active_customers": "Active customers / stores / sites live",
    "team_size": "Total team headcount",
    "funding_raised_total": "Total capital raised to date",
    "monthly_burn": "Monthly net burn",
    "runway_months": "Runway in months",
    "churn_monthly_pct": "Monthly churn, percent",
    "named_customer": "A specific named customer and its status",
    "cofounder": "A specific co-founder and their role status",
}

# Short names for UI titles.
LABELS = {
    "monthly_revenue": "Monthly revenue",
    "active_customers": "Customers live",
    "team_size": "Team size",
    "funding_raised_total": "Total raised",
    "monthly_burn": "Monthly burn",
    "runway_months": "Runway",
    "churn_monthly_pct": "Monthly churn",
    "named_customer": "Named customer",
    "cofounder": "Co-founder",
}

CUSTOMER_STATUS_RANK = {"lost": 0, "talks": 1, "pilot": 2, "paying": 3}
COFOUNDER_STATUS_RANK = {"left": 0, "advisor": 1, "active": 2}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


@dataclass
class Claim:
    """One factual statement a founder made in one meeting."""

    metric: str
    value_text: str
    quote: str
    company: str = ""
    founder: str = ""
    meeting_id: str = ""
    said_on: str = ""  # ISO date the claim was made
    subject: str | None = None  # e.g. "BlinkMart" or "Arjun Nair"
    period: str | None = None  # "monthly" | "annual" | None
    status: str | None = None  # categorical claims only
    value: float | None = None  # normalised number (INR, count, months, percent)

    @property
    def key(self) -> str:
        """Claims with the same key talk about the same fact and can be compared."""
        parts = [slug(self.company), self.metric]
        if self.subject:
            parts.append(slug(self.subject))
        return "/".join(parts)

    @property
    def said_on_date(self) -> date:
        return date.fromisoformat(self.said_on)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, raw: str) -> "Claim":
        data = json.loads(raw)
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def sentence(self) -> str:
        """Plain-English form, used as the memory text stored in Hindsight."""
        what = METRICS.get(self.metric, self.metric)
        if self.subject:
            what = f"{what}: {self.subject}"
        return (
            f"On {self.said_on}, {self.founder} of {self.company} claimed "
            f"[{what}] = {self.value_text}"
            + (f" (status: {self.status})" if self.status else "")
            + f'. Exact words: "{self.quote}"'
        )


class Severity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    INFO = "info"


class FlagState(str, Enum):
    OPEN = "open"  # needs the analyst's attention
    SUPPRESSED = "suppressed"  # memory says this was already explained
    CONSISTENT = "consistent"  # checked against memory, story holds


@dataclass
class Flag:
    """A finding about a new claim, always backed by at least one receipt."""

    kind: str  # e.g. "revenue_dropped", "customer_downgraded"
    severity: Severity
    title: str
    detail: str
    claim: Claim
    receipts: list[Claim] = field(default_factory=list)
    state: FlagState = FlagState.OPEN
    question: str = ""  # what the analyst should ask next
    memory_note: str = ""  # why memory changed this flag (learning loop)

    @property
    def id(self) -> str:
        return f"{self.claim.meeting_id}:{self.claim.key}:{self.kind}"


@dataclass
class Feedback:
    """The analyst's verdict on a flag. Retained so the agent learns."""

    flag_kind: str
    claim_key: str
    company: str
    metric: str
    verdict: str  # "real" | "explained" | "noise"
    note: str
    flagged_value: float | None
    given_on: str
