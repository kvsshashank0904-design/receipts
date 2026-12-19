"""Terminal demo: replay the whole pipeline and watch memory catch the story changing.

    python -m scripts.demo            # uses .env (Hindsight + LLM if configured)
    python -m scripts.demo --offline  # local memory + reviewed extractions, no network
"""

from __future__ import annotations

import argparse
import sys

from receipts.config import DATA, bundled_meetings, make_receipts
from receipts.engine import Receipts
from receipts.extract import CachedExtractor, SmartExtractor
from receipts.memory import LocalMemory
from receipts.models import FlagState

RED, AMBER, BLUE, GREEN, GREY, BOLD, END = "\033[91m", "\033[93m", "\033[94m", "\033[92m", "\033[90m", "\033[1m", "\033[0m"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="no Hindsight / LLM needed")
    ap.add_argument("--reset", action="store_true", help="wipe the memory banks first")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.offline:
        r = Receipts(LocalMemory(), SmartExtractor(None, CachedExtractor(DATA / "claims_gold.json"), True))
    else:
        r = make_receipts(prefer_cache=True)
    if args.reset:
        r.ledger.reset()
    print(f"{BOLD}Receipts{END} · memory: {r.ledger.memory.name} · banks: {r.ledger.ledger_bank}, {r.ledger.brain_bank}\n")

    for m in bundled_meetings():
        rep = r.process(m)
        rec, ret = sum(o.op == "recall" for o in rep.ops), sum(o.op == "retain" for o in rep.ops)
        print(f"{BOLD}{m.date}  {m.company}{END} — {m.title}  {GREY}[{len(rep.claims)} claims · "
              f"{rec} recall · {ret} retain · {rep.seconds:.1f}s]{END}")
        print(f"   {rep.summary}")
        for f in rep.flags:
            if f.state == FlagState.CONSISTENT:
                continue
            color = {"high": RED, "medium": AMBER, "info": BLUE}[f.severity.value]
            print(f"   {color}● {f.title}{END}: {f.detail}")
            for rc in f.receipts:
                print(f"     {GREY}🧾 {rc.said_on} {rc.company}: “{rc.quote}”{END}")
        print()

    print(f"{BOLD}Founder trust{END}")
    for company in ("GreenGrid Energy", "MediLoop", "Kirana Cloud"):
        t = r.trust(company)
        color = {"High": GREEN, "Medium": AMBER, "Low": RED}[t.grade]
        print(f"   {color}{t.score:3d}/100 {t.grade:6}{END} {company}")


if __name__ == "__main__":
    main()
