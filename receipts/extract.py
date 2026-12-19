"""Listener: turn a meeting transcript into structured claims.

Three extractors share one interface:
  * LLMExtractor   - the real one (Groq / Ollama / any OpenAI-compatible model)
  * CachedExtractor - reviewed extractions for the bundled demo transcripts
  * RuleExtractor  - keyword fallback so the app never dead-ends without a model
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .llm import LLM, LLMError
from .models import COFOUNDER_STATUS_RANK, CUSTOMER_STATUS_RANK, METRICS, Claim
from .normalize import normalise


@dataclass
class Meeting:
    meeting_id: str
    company: str
    founder: str
    date: str
    title: str
    transcript: str

    @classmethod
    def parse(cls, text: str, meeting_id: str = "") -> "Meeting":
        """Read the small `---` header our transcripts use."""
        header: dict[str, str] = {}
        body = text
        m = re.match(r"\s*---\s*\n(.*?)\n---\s*\n(.*)", text, re.DOTALL)
        if m:
            for line in m.group(1).splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    header[k.strip()] = v.strip()
            body = m.group(2)
        company = header.get("company", "Unknown company")
        date = header.get("date", "")
        return cls(
            meeting_id=meeting_id or f"{date}_{re.sub(r'[^a-z0-9]+', '-', company.lower()).strip('-')}",
            company=company,
            founder=header.get("founder", "Founder"),
            date=date,
            title=header.get("title", "Meeting"),
            transcript=body.strip(),
        )

    @classmethod
    def load(cls, path: Path) -> "Meeting":
        return cls.parse(path.read_text(encoding="utf-8"), meeting_id=path.stem)


class Extractor(Protocol):
    name: str

    def extract(self, meeting: Meeting) -> list[Claim]: ...


SYSTEM_PROMPT = """You extract factual claims a startup FOUNDER makes in an investor meeting.
Only extract statements made by the founder, never by the investor.
Only use these metric types:
{metrics}

Rules:
- One claim per fact. Skip opinions, plans, fundraising asks and forecasts.
- value_text: the number or status exactly as said, with units ("₹4.2 crore ARR", "1,200 stores", "about 6%").
- period: "monthly", "annual" or null. ARR/yearly revenue is "annual".
- named_customer: subject = customer name; status = one of paying | pilot | talks | lost.
  paying = they pay today. pilot = a pilot is running now. talks = only conversations or discussions,
  even if those conversations are ABOUT a future pilot ("early conversations about a pilot" = talks).
- cofounder: also extract it when a co-founder is mentioned doing their job ("Arjun hired two engineers" = active).
- cofounder: subject = co-founder full name if known; status = one of active | advisor | left.
- quote: the founder's exact sentence that contains the claim, copied verbatim.
Return JSON: {{"claims": [{{"metric": ..., "subject": ..., "value_text": ..., "period": ..., "status": ..., "quote": ...}}]}}"""


def _from_dict(d: dict, meeting: Meeting) -> Claim | None:
    metric = str(d.get("metric") or "").strip()
    if metric not in METRICS:
        return None
    status = (d.get("status") or None) and str(d["status"]).strip().lower()
    if metric == "named_customer" and status not in CUSTOMER_STATUS_RANK:
        return None
    if metric == "cofounder" and status not in COFOUNDER_STATUS_RANK:
        return None
    if metric in ("named_customer", "cofounder") and not d.get("subject"):
        return None
    claim = Claim(
        metric=metric,
        # only customers / co-founders have a subject; models often add one to plain numbers
        subject=(str(d["subject"]).strip() if d.get("subject") and metric in ("named_customer", "cofounder") else None),
        value_text=str(d.get("value_text") or "").strip(),
        period=d.get("period") or None,
        status=status,
        quote=str(d.get("quote") or "").strip(),
        company=meeting.company,
        founder=meeting.founder,
        meeting_id=meeting.meeting_id,
        said_on=meeting.date,
    )
    if not claim.value_text and not claim.status:
        return None
    if not claim.value_text:
        claim.value_text = claim.status or ""  # e.g. the model gave a status but no wording
    normalise(claim)
    if claim.metric not in ("named_customer", "cofounder") and claim.value is None:
        return None
    return claim


def _dedupe(claims: list[Claim]) -> list[Claim]:
    seen, out = set(), []
    for c in claims:
        k = (c.key, c.value, c.status)
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


class LLMExtractor:
    """Reads the transcript `passes` times in parallel and merges the results.

    A single LLM pass occasionally skips a claim (e.g. a passing mention of a co-founder).
    Two independent passes rarely skip the same one, so their union is far more reliable;
    where both report the same fact, the first pass wins.
    """

    def __init__(self, llm: LLM, passes: int = 2):
        self.llm = llm
        self.passes = passes
        self.name = f"LLM ({llm.label})"

    def _one_pass(self, meeting: Meeting) -> list[Claim]:
        metrics = "\n".join(f"- {k}: {v}" for k, v in METRICS.items())
        data = self.llm.chat_json(
            SYSTEM_PROMPT.format(metrics=metrics),
            f"Company: {meeting.company}\nFounder: {meeting.founder}\n\nTranscript:\n{meeting.transcript}",
        )
        raw = data.get("claims") or data.get("items") or []
        return [c for c in (_from_dict(d, meeting) for d in raw if isinstance(d, dict)) if c]

    def extract(self, meeting: Meeting) -> list[Claim]:
        with ThreadPoolExecutor(max_workers=self.passes) as pool:
            futures = [pool.submit(self._one_pass, meeting) for _ in range(self.passes)]
        results = []
        for f in futures:
            try:
                results.append(f.result())
            except LLMError:
                continue
        if not results:
            raise LLMError("every extraction pass failed")
        merged: dict[str, Claim] = {}
        for claims in results:
            for c in claims:
                merged.setdefault(c.key, c)
        return list(merged.values())


class CachedExtractor:
    """Human-reviewed extractions of the bundled transcripts (also the eval gold set)."""

    name = "Cached (reviewed)"

    def __init__(self, path: Path):
        self.data = json.loads(path.read_text(encoding="utf-8"))

    def has(self, meeting: Meeting) -> bool:
        return f"{meeting.meeting_id}.md" in self.data

    def extract(self, meeting: Meeting) -> list[Claim]:
        raw = self.data.get(f"{meeting.meeting_id}.md", [])
        return _dedupe([c for c in (_from_dict(d, meeting) for d in raw) if c])


class RuleExtractor:
    """Keyword fallback for live typed statements when no LLM is configured."""

    name = "Rules (offline fallback)"

    PATTERNS = [  # order matters: the first match wins
        ("monthly_burn", r"\bburn"),
        ("runway_months", r"runway"),
        ("funding_raised_total", r"\braised\b"),
        ("churn_monthly_pct", r"churn"),
        ("monthly_revenue", r"(mrr|arr|revenue|recurring|₹.*\b(a|per) month)"),
        ("team_size", r"\b(team|people|employees|headcount)\b"),
        ("active_customers", r"\b(stores|factories|customers live|pharmacies|clinics|merchants)\b"),
    ]

    def extract(self, meeting: Meeting) -> list[Claim]:
        claims: list[dict] = []
        sentences = []
        for line in re.split(r"(?<=[.!?])\s+|\n", meeting.transcript):
            line = re.sub(r"^[A-Z ]+:\s*", "", line.strip())
            # one spoken sentence often holds several claims: split into clauses
            sentences += [p for p in re.split(r",\s+(?:and\s+)?|\s+and\s+(?=(?:we|our|runway|burn|churn|the team|team|doing|have|had|at|[A-Z]))", line) if p]
        for s in sentences:
            text = re.sub(r"^[A-Z ]+:\s*", "", s.strip())
            if not text or not re.search(r"\d", text) and not re.search(r"pilot|paying|talks|conversation|advis|left|co-?founder", text, re.I):
                continue
            low = text.lower()
            m = re.search(r"\b([A-Z][a-zA-Z]+(?:\s[A-Z][a-zA-Z]+)?)\b[^.]*\b(paying customer|pilot|conversations?|talks|churned|stopped)", text)
            if m and m.group(1).lower() not in {"we", "the", "our", "they", "it"}:
                word = m.group(2).lower()
                status = "paying" if "paying" in word else "pilot" if "pilot" in word else "lost" if word in ("churned", "stopped") else "talks"
                if "conversation" in low and "pilot" in low:
                    status = "talks"
                claims.append({"metric": "named_customer", "subject": re.sub(r"^(The|A|An|Our)\s+", "", m.group(1)), "value_text": word, "status": status, "quote": text})
                continue
            m = re.search(r"\b([A-Z][a-z]+)\b[^.]*\b(advis\w+|left|moved on|runs|leads)", text)
            if m and "co-founder" in low or (m and re.search(r"advis|left|moved on", low)):
                word = m.group(2).lower()
                status = "advisor" if word.startswith("advis") else "left" if word in ("left", "moved on") else "active"
                claims.append({"metric": "cofounder", "subject": m.group(1), "value_text": word, "status": status, "quote": text})
                continue
            for metric, pat in self.PATTERNS:
                if re.search(pat, low) and re.search(r"\d", text):
                    claims.append({"metric": metric, "value_text": text, "period": "annual" if "arr" in low else None, "quote": text})
                    break
        return _dedupe([c for c in (_from_dict(d, meeting) for d in claims) if c])


class SmartExtractor:
    """Use reviewed cache for bundled meetings when asked, else LLM, else rules."""

    def __init__(self, llm: LLM | None, cache: CachedExtractor | None, prefer_cache: bool):
        self.llm = LLMExtractor(llm) if llm else None
        self.cache = cache
        self.prefer_cache = prefer_cache
        self.rules = RuleExtractor()
        self.last_used = ""

    @property
    def name(self) -> str:
        return self.last_used or (self.llm.name if self.llm else self.rules.name)

    def extract(self, meeting: Meeting) -> list[Claim]:
        if self.cache and self.cache.has(meeting) and (self.prefer_cache or not self.llm):
            self.last_used = self.cache.name
            return self.cache.extract(meeting)
        if self.llm:
            try:
                claims = self.llm.extract(meeting)
                self.last_used = self.llm.name
                return claims
            except LLMError:
                pass  # fall through: never leave the analyst with nothing
        self.last_used = self.rules.name
        return self.rules.extract(meeting)
