"""Receipts as three collaborating agents on Band.

    analyst ──transcript──► @Listener ──claims──► @Detective ──flags──► room
                                                     │                    │
                                       Hindsight recall/retain     analyst verdicts
                                                                          ▼
                                                    @Scribe ──retain feedback / reflect memo──► room

All three share one Hindsight-backed `Receipts` engine, so what the Scribe learns
from the analyst changes what the Detective flags next time.

Setup (once): in the Band web app, Agents > Connect remote agent, three times.
Put each ID + API key into agent_config.yaml (see agent_config.example.yaml).
Run:  python -m receipts.agents.band_agents
In Band Desktop, add the three agents to a room and paste a transcript to @Listener.
"""

from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path

import yaml
from band import Agent, configure_logging
from band.core import SimpleAdapter
from band.core.delivery import relay_reply

from receipts.config import ROOT, make_receipts
from receipts.engine import Receipts, Report, describe
from receipts.extract import Meeting
from receipts.models import LABELS, FlagState

log = logging.getLogger("receipts.band")
CONFIG = ROOT / "agent_config.yaml"


class Shared:
    """State the three agents share inside one process."""

    def __init__(self, engine: Receipts, ids: dict[str, str]):
        self.engine = engine
        self.ids = ids  # agent name -> Band agent id
        self.pending: dict[str, tuple[Meeting, list, str]] = {}  # meeting_id -> (meeting, claims, analyst)
        self.last_report: Report | None = None
        self.last_analyst: str | None = None


def format_report(r: Report) -> str:
    lines = [f"**{r.meeting.company} · {r.meeting.date}** — {r.summary}"]
    for i, f in enumerate(r.flags, 1):
        if f.state == FlagState.CONSISTENT:
            continue
        icon = {"high": "🔴", "medium": "🟠", "info": "🔵"}[f.severity.value]
        if f.state == FlagState.SUPPRESSED:
            icon = "⚪"
        lines.append(f"\n{icon} **#{i} {f.title}**\n{f.detail}")
        lines.append(f"> Today: “{f.claim.quote}”")
        for rc in f.receipts:
            lines.append(f"> 🧾 {rc.said_on} ({rc.company}): “{rc.quote}”")
        if f.memory_note:
            lines.append(f"🧠 {f.memory_note}")
        if f.question and f.state == FlagState.OPEN:
            lines.append(f"❓ Ask: {f.question}")
    ok = len(r.consistent)
    if ok:
        lines.append(f"\n✅ {ok} claim(s) match earlier meetings.")
    if r.open_flags:
        lines.append("\nTell @Scribe your verdict, e.g. `explained 2 support was outsourced`, `real 1`, `noise 3`.")
    return "\n".join(lines)


class ListenerAdapter(SimpleAdapter):
    """Reads a transcript and extracts claims, then hands them to the Detective."""

    def __init__(self, shared: Shared):
        super().__init__()
        self.shared = shared

    async def on_message(self, msg, tools, history, participants_msg, contacts_msg, *, is_session_bootstrap, room_id):
        text = msg.content or ""
        if "---" not in text and ":" not in text:
            await relay_reply(tools, "Paste a meeting transcript (with a `---` header: company, founder, date, title).",
                              mentions=[msg.sender_id])
            return
        meeting = Meeting.parse(re.sub(r"@\S+\s*", "", text, count=1))
        claims = await asyncio.to_thread(self.shared.engine.extractor.extract, meeting)
        self.shared.pending[meeting.meeting_id] = (meeting, claims, msg.sender_id)
        listing = "\n".join(f"- {LABELS[c.metric]}: {describe(c)} — “{c.quote}”" for c in claims) or "- (none)"
        await relay_reply(
            tools,
            f"Heard {len(claims)} claim(s) from {meeting.founder} ({meeting.company}, {meeting.date}):\n{listing}\n\n"
            f"Detective, please check meeting `{meeting.meeting_id}` against memory.",
            mentions=[self.shared.ids["detective"]],
        )


class DetectiveAdapter(SimpleAdapter):
    """Recalls receipts from Hindsight and flags anything that changed."""

    def __init__(self, shared: Shared):
        super().__init__()
        self.shared = shared

    async def on_message(self, msg, tools, history, participants_msg, contacts_msg, *, is_session_bootstrap, room_id):
        m = re.search(r"`([^`]+)`", msg.content or "")
        if not m or m.group(1) not in self.shared.pending:
            await relay_reply(tools, "I check meetings the Listener hands me. Send the transcript to the Listener.",
                              mentions=[msg.sender_id])
            return
        meeting, claims, analyst = self.shared.pending.pop(m.group(1))
        report = await asyncio.to_thread(self.shared.engine.process, meeting, True, claims)
        self.shared.last_report, self.shared.last_analyst = report, analyst
        await relay_reply(tools, format_report(report), mentions=[analyst, self.shared.ids["scribe"]])


class ScribeAdapter(SimpleAdapter):
    """Turns the analyst's verdicts into memory, and writes trust memos with reflect."""

    def __init__(self, shared: Shared):
        super().__init__()
        self.shared = shared

    async def on_message(self, msg, tools, history, participants_msg, contacts_msg, *, is_session_bootstrap, room_id):
        text = re.sub(r"@\S+\s*", "", msg.content or "").strip()
        engine, report = self.shared.engine, self.shared.last_report

        if msg.sender_id == self.shared.ids.get("detective") and report:
            t = await asyncio.to_thread(engine.trust, report.meeting.company)
            await relay_reply(tools, f"Noted. {t.company} trust score is now **{t.score}/100 ({t.grade})**.",
                              mentions=[self.shared.last_analyst or msg.sender_id])
            return

        verdict = re.match(r"(real|explained|noise)\s+#?(\d+)\s*(.*)", text, re.IGNORECASE)
        if verdict and report:
            idx = int(verdict.group(2)) - 1
            if not 0 <= idx < len(report.flags):
                await relay_reply(tools, f"There is no flag #{idx + 1} in the last report.", mentions=[msg.sender_id])
                return
            flag = report.flags[idx]
            await asyncio.to_thread(engine.give_feedback, flag, verdict.group(1).lower(), verdict.group(3))
            await relay_reply(tools, f"Retained to Hindsight: “{flag.title}” is **{verdict.group(1).lower()}**"
                              + (f" ({verdict.group(3)})" if verdict.group(3) else "")
                              + ". The Detective will use this next time.", mentions=[msg.sender_id])
            return

        memo = re.match(r"(memo|trust)\s+(.+)", text, re.IGNORECASE)
        if memo:
            company = memo.group(2).strip()
            t = await asyncio.to_thread(engine.trust, company)
            answer = await asyncio.to_thread(
                engine.ask, f"Write a short diligence memo on {company}: how its founder's story changed over time, "
                            "which changes were explained, and what to verify before investing.", company)
            await relay_reply(tools, f"**{company} — trust {t.score}/100 ({t.grade})**\n\n{answer}",
                              mentions=[msg.sender_id])
            return

        answer = await asyncio.to_thread(engine.ask, text)
        await relay_reply(tools, answer, mentions=[msg.sender_id])


async def main(config_path: Path = CONFIG) -> None:
    configure_logging()
    if not config_path.exists():
        raise SystemExit(f"Missing {config_path.name}. Copy agent_config.example.yaml and fill in the Band IDs/keys.")
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    names = {"listener": "receipts_listener", "detective": "receipts_detective", "scribe": "receipts_scribe"}
    ids = {role: cfg[key]["agent_id"] for role, key in names.items()}
    shared = Shared(make_receipts(), ids)
    agents = [
        Agent.from_config(names["listener"], adapter=ListenerAdapter(shared), config_path=str(config_path)),
        Agent.from_config(names["detective"], adapter=DetectiveAdapter(shared), config_path=str(config_path)),
        Agent.from_config(names["scribe"], adapter=ScribeAdapter(shared), config_path=str(config_path)),
    ]
    log.info("Receipts agents online: %s", ", ".join(names.values()))
    await asyncio.gather(*(a.run() for a in agents))


if __name__ == "__main__":
    asyncio.run(main())
