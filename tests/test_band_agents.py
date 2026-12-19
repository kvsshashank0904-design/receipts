"""Drive the three Band adapters in-process with a fake platform (no network)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import receipts.agents.band_agents as ba
from receipts.config import TRANSCRIPTS
from tests.test_receipts import make, run_until

SENT: list[tuple[str, list]] = []


async def fake_relay(tools, text, mentions=None):
    SENT.append((text, mentions))
    return True


def msg(content, sender="analyst-1"):
    return SimpleNamespace(content=content, sender_id=sender, room_id="room", sender_name="Meera")


def call(adapter, m):
    asyncio.run(adapter.on_message(m, None, [], None, None, is_session_bootstrap=False, room_id="room"))


def test_listener_detective_scribe_flow(monkeypatch):
    monkeypatch.setattr(ba, "relay_reply", fake_relay)
    SENT.clear()
    engine = make()
    run_until(engine, "2026-04-01")
    shared = ba.Shared(engine, {"listener": "L", "detective": "D", "scribe": "S"})
    listener, detective, scribe = ba.ListenerAdapter(shared), ba.DetectiveAdapter(shared), ba.ScribeAdapter(shared)

    transcript = (TRANSCRIPTS / "2026-04-08_kirana-cloud.md").read_text(encoding="utf-8")
    call(listener, msg("@Listener " + transcript))
    text, mentions = SENT[-1]
    assert "Heard 5 claim(s)" in text and mentions == ["D"]

    call(detective, msg(text, sender="L"))
    text, mentions = SENT[-1]
    assert "Monthly revenue went down" in text and "🧾" in text and mentions == ["analyst-1", "S"]

    call(scribe, msg(text, sender="D"))
    assert "trust score is now" in SENT[-1][0]

    team_idx = next(i for i, f in enumerate(shared.last_report.flags, 1) if f.kind == "team_shrank")
    call(scribe, msg(f"@Scribe explained {team_idx} support outsourced to Indore"))
    assert "Retained to Hindsight" in SENT[-1][0]
    assert any(fb.verdict == "explained" for fb in engine.ledger.all_feedback())
