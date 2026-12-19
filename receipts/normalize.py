"""Turn messy spoken numbers into comparable values.

"₹4.2 crore ARR", "40L MRR", "$500k", "1,200 stores", "under 2%" all become plain
floats. Doing this in code (not in the LLM) is what makes contradiction checks
trustworthy: the model never decides whether two numbers differ.
"""

from __future__ import annotations

import re

from .models import Claim

USD_TO_INR = 85.0  # fixed rate keeps comparisons stable across meetings

_MULTIPLIERS = {
    "crore": 1e7, "crores": 1e7, "cr": 1e7,
    "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "l": 1e5,
    "million": 1e6, "mn": 1e6, "m": 1e6,
    "billion": 1e9, "bn": 1e9, "b": 1e9,
    "thousand": 1e3, "k": 1e3,
}

_NUMBER = re.compile(
    r"(?P<num>\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?P<mult>crores?|cr|lakhs?|lacs?|million|mn|billion|bn|thousand|[lkmb])?\b",
    re.IGNORECASE,
)

MONEY_METRICS = {"monthly_revenue", "funding_raised_total", "monthly_burn"}
CATEGORICAL_METRICS = {"named_customer", "cofounder"}


def parse_number(text: str) -> float | None:
    """First number in the text, with Indian/Western multipliers applied."""
    match = _NUMBER.search(text.replace("₹", " ").replace("$", " $"))
    if not match:
        return None
    value = float(match.group("num").replace(",", ""))
    mult = (match.group("mult") or "").lower()
    if mult:
        value *= _MULTIPLIERS[mult]
    return value


def is_usd(text: str) -> bool:
    return "$" in text or re.search(r"\b(usd|dollars?)\b", text, re.IGNORECASE) is not None


def is_annual(claim: Claim) -> bool:
    if claim.period == "annual":
        return True
    return re.search(r"\b(arr|annual|per year|a year|yearly)\b", claim.value_text, re.IGNORECASE) is not None


def normalise(claim: Claim) -> Claim:
    """Fill `claim.value` with a comparable number (INR per month for revenue)."""
    if claim.metric in CATEGORICAL_METRICS:
        claim.value = None
        if claim.status:
            claim.status = claim.status.strip().lower()
        return claim

    value = parse_number(claim.value_text)
    if value is None:
        value = parse_number(claim.quote)
    if value is None:
        claim.value = None
        return claim

    if claim.metric in MONEY_METRICS:
        if is_usd(claim.value_text):
            value *= USD_TO_INR
        if claim.metric in {"monthly_revenue", "monthly_burn"} and is_annual(claim):
            value /= 12.0
            claim.period = "monthly (from annual)"
    claim.value = round(value, 2)
    return claim


def money(value: float | None) -> str:
    """Format INR the way Indian investors read it."""
    if value is None:
        return "?"
    if value >= 1e7:
        return f"₹{value / 1e7:.2f} Cr"
    if value >= 1e5:
        return f"₹{value / 1e5:.1f} L"
    return f"₹{value:,.0f}"


def show(metric: str, value: float | None) -> str:
    if value is None:
        return "?"
    if metric in MONEY_METRICS:
        return money(value)
    if metric == "churn_monthly_pct":
        return f"{value:g}%"
    if metric == "runway_months":
        return f"{value:g} months"
    return f"{value:,.0f}"
