# Three Agents, One Hindsight Memory, Zero Direct Messages

Most multi-agent demos I've seen coordinate by passing messages: agent A summarises for agent B, B summarises for C, and by the end nobody remembers what the user actually said. When we split Receipts into three agents, we did it differently. The agents barely talk to each other at all. They share one [Hindsight](https://github.com/vectorize-io/hindsight) memory, and that turned out to be the coordination layer.

Receipts is a diligence agent for investors. It remembers every claim a startup founder makes across meetings and flags when the story changes, with the founder's earlier quote and date as the "receipt". My part was the multi-agent version on [Band](https://www.band.ai), and the testing that keeps it honest.

## The three roles

- **Listener** reads a meeting transcript and extracts the founder's claims with an LLM: revenue, customers, team, funding, runway, churn, named customers, co-founders.
- **Detective** recalls what the founder said before about each claim and flags anything that changed.
- **Scribe** turns the analyst's verdicts ("explained", "real", "noise") into memory, and writes trust memos with Hindsight's `reflect`.

In a Band room it reads like a small diligence team. The analyst pastes a transcript to `@Listener`, which replies with the claims it heard and hands off to `@Detective`. The Detective posts the flags with receipts. The analyst answers `@Scribe` with `explained 2 support was outsourced`.

## One engine, three adapters

Each agent is a Band `SimpleAdapter` with one `on_message` method. All three hold a reference to the same `Receipts` engine, which is backed by Hindsight:

```python
shared = Shared(make_receipts(), ids)
agents = [
    Agent.from_config(names["listener"], adapter=ListenerAdapter(shared), config_path=str(config_path)),
    Agent.from_config(names["detective"], adapter=DetectiveAdapter(shared), config_path=str(config_path)),
    Agent.from_config(names["scribe"], adapter=ScribeAdapter(shared), config_path=str(config_path)),
]
await asyncio.gather(*(a.run() for a in agents))
```

The only message one agent sends another is a short handoff: "Detective, please check meeting `2026-04-08_kirana-cloud`." The claims themselves aren't pasted from agent to agent. The Detective recalls receipts from memory:

```python
meeting, claims, analyst = self.shared.pending.pop(m.group(1))
report = await asyncio.to_thread(self.shared.engine.process, meeting, True, claims)
self.shared.last_report, self.shared.last_analyst = report, analyst
await relay_reply(tools, format_report(report), mentions=[analyst, self.shared.ids["scribe"]])
```

The Hindsight client is synchronous, so each engine call runs in `asyncio.to_thread`. That keeps Band's event loop free while memory calls are in flight.

## Why shared memory beats message passing

The Scribe never tells the Detective anything. But when the analyst tells the Scribe that a team-size drop was explained, the Scribe retains that verdict in Hindsight. The next time the Detective checks a meeting, it recalls the verdict before raising the same alert, and shows the card greyed out with *"Not raised again: you marked this as explained."*

That gives three properties I wouldn't get from chained messages:

1. **Nothing is lost in a summary.** The Detective compares exact numbers recalled from memory, not a paraphrase of them.
2. **Order doesn't matter.** A verdict given today affects a check run next week, by any agent, after a restart.
3. **Each agent stays small.** No agent needs the others' history. Each handles one kind of message.

## Testing agents without a network

Band needs registered agents and API keys, and Hindsight needs a server. Neither should be required to know whether the logic works. So the tests drive all three adapters in one process, with a fake for Band's reply function and an in-process stand-in for memory that has the same interface:

```python
call(listener, msg("@Listener " + transcript))
text, mentions = SENT[-1]
assert "Heard 5 claim(s)" in text and mentions == ["D"]

call(detective, msg(text, sender="L"))
text, mentions = SENT[-1]
assert "Monthly revenue went down" in text and "🧾" in text and mentions == ["analyst-1", "S"]
```

The full suite has 25 tests and runs in a couple of seconds. It checks that every planted contradiction in the demo data is caught, that an honest founder isn't flagged, that every flag carries a dated receipt, and that the learning rules behave.

## Measuring the part that is probabilistic

The only step that uses an LLM is the Listener's claim extraction. Everything downstream is deterministic. So we measured the Listener on its own, against 60 claims reviewed by hand across 11 meeting transcripts, with a script in the repo.

The first run told us something useful. The values were almost all right, but the model kept filling in a "subject" for plain numbers, writing "mediloop" next to a revenue figure, for example. That broke the match against earlier claims. We fixed it in code by keeping a subject only for customers and co-founders, then re-ran the evaluation. Even with a small model running locally on a laptop (`qwen3:4b-instruct`), extraction scored **98% precision and 95% recall**.

That's the point of keeping the LLM's job small: when it goes wrong, you can measure it and fix it in one place.

## Before and after

With memory off, the agents read the 8 April meeting and say nothing looks inconsistent. That's true inside one meeting. With shared Hindsight memory, the Detective posts three flagged changes with dated receipts, and the Scribe reports the founder's trust score falling. After the analyst's verdict, the next report is different: the explained change is remembered and no longer raised.

## Takeaways

1. **Coordinate through memory, not chat.** Shared, durable state is easier to reason about than a chain of summaries.
2. **Keep the handoff message tiny.** An ID is enough when the facts live in memory.
3. **Fake the platform in tests.** Adapters are easy to test in one process once Band's send call is swapped out.
4. **Isolate the probabilistic step and score it.** One script against reviewed data showed the real bug in minutes.
5. **Don't block the event loop.** Wrap synchronous memory calls in `to_thread` inside async agents.

If you're building agents that need to work together over days, not just one conversation, read the [Hindsight docs](https://hindsight.vectorize.io/) and what [agent memory](https://vectorize.io/what-is-agent-memory) can be. Shared memory let three small agents behave like one team that remembers.
