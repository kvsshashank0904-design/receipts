# ₹40 Lakh MRR Became ₹4.2 Crore ARR. Hindsight Remembered.

In March the founder told us, *"We crossed ₹40 lakh MRR last month."* Five weeks later the same founder said, *"We're at about ₹4.2 crore ARR today."*

Both sound like good news, and nobody in the room blinked. But ₹4.2 crore a year is ₹35 lakh a month. Revenue had dropped 12%, and the change of units hid it.

This is a familiar pattern in startup diligence, and it usually isn't deliberate. A founder rounds up in one meeting and switches to a flattering unit in the next. A "paying customer" in January becomes "the pilot" in March and "early conversations" in May. The analyst on the other side is tracking forty companies and can't re-read three months of notes before every call.

So I built **Receipts**: an agent that remembers every claim a founder makes, with the date they said it, and puts the earlier quote next to anything that changed. The memory layer is [Hindsight](https://github.com/vectorize-io/hindsight), and that choice shaped almost every design decision below.

## What it does

You give Receipts a meeting transcript. It does three things:

1. **Listens.** An LLM pulls out the founder's factual claims: revenue, customers, team size, total raised, burn, runway, churn, named customers and co-founders.
2. **Checks.** For each claim, it recalls from memory everything this founder said about the same fact before, and compares them.
3. **Remembers.** It stores the new claims, any flags it raised, and the analyst's verdict on each flag.

The output is a stack of cards. Red means the story changed, grey means you already accepted an explanation, and green means it matches what the founder said earlier:

```
🔴 Monthly revenue went down
   ₹40.0 L on 2026-03-03 → ₹35.0 L now (-12%). Stated as "₹4.2 crore ARR", which is ₹35.0 L a month.
   🗣️ Today: "We're at about ₹4.2 crore ARR today."
   🧾 2026-03-03: "We crossed ₹40 lakh MRR last month."
   ❓ Ask next: What happened to monthly revenue since 2026-03-03?
```

The 🧾 line is the whole product. Without it, a flag is just an opinion. With it, the analyst can say, "On the 3rd of March you told me this," and the conversation changes.

## The one rule I didn't break: the LLM extracts, code judges

The obvious design is to hand the model two transcripts and ask, *"Is there a contradiction?"* I decided against it early. Whether ₹40 L a month is more than ₹4.2 Cr a year is arithmetic, not judgement. A model asked to make that call can get it wrong in a way nobody can audit, and in this product a wrong call is an accusation against a real person.

So I split the work. The LLM does the one thing it's good at, turning messy speech into structured claims, and plain Python does the comparison:

```python
def normalise(claim: Claim) -> Claim:
    """Fill `claim.value` with a comparable number (INR per month for revenue)."""
    ...
    value = parse_number(claim.value_text)
    ...
    if claim.metric in MONEY_METRICS:
        if is_usd(claim.value_text):
            value *= USD_TO_INR
        if claim.metric in {"monthly_revenue", "monthly_burn"} and is_annual(claim):
            value /= 12.0
            claim.period = "monthly (from annual)"
    claim.value = round(value, 2)
    return claim
```

The detective rules are deliberately boring. Revenue below the last claim by more than 7% is a flag. Total capital raised can never go down. Runway should shrink by the number of months that passed, unless new money came in. Customer status follows a ladder: *paying > pilot > talks > lost*. Because none of this is a model judgment, every flag can be explained line by line, and one rule is enforced in code: **no receipt, no flag.**

When the output effectively says "this founder may be misleading you," a hallucinated accusation is far worse than a missed one.

## Why memory is the whole product

Here's the before/after that makes the case. I ran the same April meeting twice.

**Without memory**, the assistant read the transcript and said: *"Kirana Cloud shared 5 metrics. Nothing in this conversation looks inconsistent."* That's correct. Inside one meeting, nothing is inconsistent.

![Without memory: "nothing in this conversation looks inconsistent"](https://raw.githubusercontent.com/kvsshashank0904-design/receipts/main/docs/screenshots/1-memory-off.jpg)

**With memory**, the same transcript produced three red cards: the ARR/MRR revenue drop, the co-founder moving from "runs engineering" to "advising part-time", and the team shrinking from 20 to 14. Each card had the earlier quote and date attached.

![With Hindsight memory: three red cards, each with a dated receipt](https://raw.githubusercontent.com/kvsshashank0904-design/receipts/main/docs/screenshots/2-memory-on-receipts.png)

Most "agent memory" demos stay vague about what the memory is doing. Here it's concrete: the contradiction exists *only* across time. A stateless agent can't find it, however good the model is.

## How I use Hindsight

[Hindsight](https://hindsight.vectorize.io/) has three core operations: `retain`, `recall` and `reflect`. I ended up using two memory banks per fund, because I needed two different kinds of memory.

**The ledger bank** holds exact facts. Each claim is retained as one memory with structured metadata, tags and the date it was said:

```python
self.memory.retain(
    self.ledger_bank,
    c.sentence(),                                   # human-readable, for search
    timestamp=f"{c.said_on}T12:00:00Z",             # when the founder said it
    metadata={"kind": "claim", "claim": c.to_json()},
    tags=["kind:claim", f"company:{slug(c.company)}", f"metric:{c.metric}"],
    entities=[{"text": c.company, "type": "ORGANIZATION"},
              {"text": c.founder, "type": "PERSON"}],
)
```

To check a new claim, I recall with a natural-language query plus strict tag matching. The query does semantic ranking, and the tags guarantee I never compare Kirana Cloud's revenue with MediLoop's:

```python
query = f"What did {c.founder} of {c.company} say about {METRICS[c.metric]}?"
recalled = self.memory.recall(self.ledger_bank, query,
                              tags=self._claim_tags(c), match_all=True)   # tags_match="all_strict"
```

The metadata comes back exactly as I stored it, so the Detective compares real numbers, not a paraphrase of them.

**The brain bank** holds understanding. Full transcripts and the analyst's notes go here with Hindsight's normal extraction. Hindsight builds an entity graph and consolidated observations from them, and `reflect` can then answer questions like *"How has Kirana Cloud's story changed, and what should I verify before investing?"* using everything at once.

My favourite feature came almost for free from this setup. Because every named customer is tagged as an entity, one recall across the whole pipeline returned this:

> **BlinkMart is also claimed by 2 other startups.** Kirana Cloud said *paying* on 14 January, but by 3 March it was *"pilot"*. MediLoop says *paying* (since 28 January). At least one startup has already walked this logo back. Verify BlinkMart directly.

No analyst cross-references logos across forty companies by hand. Memory does.

## It learns from the analyst, not just the founder

Storing claims isn't learning. Learning means the agent behaves differently because of what happened before. Receipts has three buttons on every red card: **Real**, **Explained** and **Noise** (a false alarm). Each verdict is retained, and the Detective recalls it before raising the same alert again:

```python
if fb.verdict in ("explained", "noise"):
    not_worse = (
        fb.flagged_value is None or f.claim.value is None
        or f.claim.value >= fb.flagged_value * 0.95
    )
    if not_worse:
        f.state = FlagState.SUPPRESSED
        ...
        return
    f.memory_note = (f"You accepted an explanation on {fb.given_on}, but it got worse since "
                     f"({show(f.claim.metric, fb.flagged_value)} → {show(f.claim.metric, f.claim.value)}).")
    f.severity = Severity.HIGH
```

In practice:

- I mark "team went from 20 to 14" as *explained: support outsourced to a partner in Indore*. When I re-run that meeting, the card turns grey and quotes my own note back to me.
- I accept an explanation for April's revenue dip. In May revenue falls further, to ₹25 L, and the alert comes back as high severity: *you accepted an explanation, but it got worse since.* That's what an experienced partner would say.
- After I confirm one team-size alert as a real problem, medium-severity team-size alerts on *other* companies get raised to high. The agent has learned what I care about.

Each explanation also becomes a Hindsight **directive** on the brain bank, so `reflect` memos take into account the context I accepted.

![After the analyst explains the team change, the alert is remembered and not raised again](https://raw.githubusercontent.com/kvsshashank0904-design/receipts/main/docs/screenshots/3-learned-not-raised-again.png)

It also checks statements typed live. Pretend to be the founder, claim you've "only raised ₹2 crore", and it puts January's "₹3 crore from Northstar Angels" back in front of you:

![A live statement checked against everything the founder said before](https://raw.githubusercontent.com/kvsshashank0904-design/receipts/main/docs/screenshots/4-try-to-fool-it.png)

## Three agents, one memory

Receipts also runs as three agents on [Band](https://www.band.ai): a **Listener** that extracts claims, a **Detective** that recalls receipts and posts flags, and a **Scribe** that turns my replies (`explained 2 support was outsourced`) into memory and writes trust memos with `reflect`. They share one Hindsight-backed engine. The Scribe never talks to the Detective directly, yet the Detective's next report changes, because they both read and write the same memory. Shared memory turned out to be the cleanest way to coordinate them.

## Lessons learned

1. **Don't let the model judge what arithmetic can.** Use the LLM for language and code for logic. Every flag became explainable the day I made this split.
2. **Keep two kinds of memory.** Exact facts need structured metadata and strict tags. Understanding needs extraction, entities and reflection. They have different jobs, so they live in different banks.
3. **Store when, not just what.** A claim without a date is useless for contradiction detection. Passing the meeting date as the retain `timestamp` made every receipt citable.
4. **Feedback is memory too.** Retaining the analyst's verdicts, rather than keeping them in UI state, is what made the agent improve between sessions instead of only within one.
5. **Be honest about what a flag means.** A changed number isn't proof of lying. Receipts shows the change, the receipt and the question to ask. The human decides. That's why the cards say "the story changed" rather than "contradiction": it's more accurate, and it gives the analyst a question to ask instead of a verdict.

The hard part wasn't the model. It was deciding what the agent should remember, in what shape, and what it should do differently next time. Hindsight let me spend my time on those decisions instead of on vector-store plumbing. If you're building agents that need to get better over time, start by reading what [agent memory actually means](https://vectorize.io/what-is-agent-memory). Then think about what your agent should know next week that it doesn't know today.
