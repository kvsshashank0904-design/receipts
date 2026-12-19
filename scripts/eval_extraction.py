"""Score the LLM Listener against the reviewed claims in data/claims_gold.json.

    python -m scripts.eval_extraction                 # uses .env (Groq etc.)
    LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen3:4b-instruct python -m scripts.eval_extraction

A claim counts as found when metric, subject and normalised value/status all match.
"""

from __future__ import annotations

import sys
import time

from receipts.config import DATA, bundled_meetings, make_llm
from receipts.extract import CachedExtractor, LLMExtractor
from receipts.models import slug


def ident(c):
    value = c.status if c.metric in ("named_customer", "cofounder") else round(c.value or 0, -3 if (c.value or 0) > 1e4 else 0)
    subject = slug(c.subject or "")
    if c.metric == "cofounder":
        subject = subject.split("-")[0]  # "Arjun" == "Arjun Nair", as the app's name matching does
    return (c.metric, subject, value)


def main() -> int:
    llm = make_llm()
    if not llm:
        print("No LLM configured (set GROQ_API_KEY or LLM_BASE_URL/LLM_MODEL).")
        return 1
    gold, extractor = CachedExtractor(DATA / "claims_gold.json"), LLMExtractor(llm)
    tp = fp = fn = 0
    t0 = time.time()
    for m in bundled_meetings():
        want = {ident(c) for c in gold.extract(m)}
        got = {ident(c) for c in extractor.extract(m)}
        tp += len(want & got)
        fp += len(got - want)
        fn += len(want - got)
        miss = ", ".join(f"{a}:{b or ''}={c}" for a, b, c in sorted(want - got, key=str))
        extra = ", ".join(f"{a}:{b or ''}={c}" for a, b, c in sorted(got - want, key=str))
        print(f"{m.meeting_id:28} found {len(want & got)}/{len(want)}"
              + (f" | missed: {miss}" if miss else "") + (f" | extra: {extra}" if extra else ""))
    p = tp / max(tp + fp, 1)
    r = tp / max(tp + fn, 1)
    print(f"\n{llm.label}: precision {p:.0%}  recall {r:.0%}  F1 {2 * p * r / max(p + r, 1e-9):.0%}  "
          f"({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
