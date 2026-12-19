"""Put Hindsight memory in the state the demo starts from: everything before 8 April.

    python -m scripts.prepare_demo
"""

from __future__ import annotations

import sys

from receipts.config import bundled_meetings, make_receipts


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    r = make_receipts(prefer_cache=True)
    print(f"memory: {r.ledger.memory.name}; resetting banks…")
    r.ledger.reset()
    for m in bundled_meetings():
        if m.date < "2026-04-08":
            rep = r.process(m)
            print(f"  {m.date} {m.company}: {len(rep.claims)} claims ({rep.seconds:.1f}s)")
    print("ready")


if __name__ == "__main__":
    main()
