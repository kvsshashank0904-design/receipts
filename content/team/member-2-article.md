# Two Hindsight Memory Banks: One for Facts, One for Judgement

When I started building Receipts, an agent that remembers every claim a startup founder makes to an investor, it's tempting to treat memory as one thing: put text in, get relevant text back. That view doesn't survive the first real requirement.

Receipts has to answer two very different kinds of question. The first is exact: *"What number did this founder give for monthly revenue on the 3rd of March?"* The second is fuzzy: *"How reliable has this founder been over five meetings?"* These pull in opposite directions: the first needs the stored fact back untouched, the second needs memory to summarise and connect. Splitting memory in two, both on [Hindsight](https://github.com/vectorize-io/hindsight), was the most important design decision in the project.

## What Receipts does

An analyst gives Receipts a meeting transcript. An LLM extracts the founder's factual claims: revenue, customers, team size, total raised, runway, churn, named customers and co-founders. Receipts then recalls everything the founder said before about the same fact and flags anything that changed. Each flag comes with a **receipt**: the earlier quote and the date it was said.

A typical flag looks like this:

```
🔴 Monthly revenue went down
   ₹40.0 L on 2026-03-03 → ₹35.0 L now (-12%). Stated as "₹4.2 crore ARR", which is ₹35.0 L a month.
   🧾 2026-03-03: "We crossed ₹40 lakh MRR last month."
```

That flag only works if memory gives back *exactly* what was stored. A paraphrase like "the founder mentioned strong revenue in March" is useless for arithmetic.

## Bank one: the ledger (facts)

The ledger bank stores one memory per claim. The memory text is a readable sentence for search, and the real payload rides along as structured metadata, tags and a timestamp:

```python
self.memory.retain(
    self.ledger_bank,
    c.sentence(),
    timestamp=f"{c.said_on}T12:00:00Z",
    metadata={"kind": "claim", "claim": c.to_json()},
    tags=self._claim_tags(c),
    entities=entities,
    document_id=f"claim:{c.meeting_id}:{c.key}",
)
```

Three details do most of the work.

**The timestamp is when the founder said it,** not when I stored it. Every receipt needs a date, and replaying old meetings has to put facts in the right order.

**Tags make recall exact.** Every claim carries `kind:claim`, `company:<slug>` and `metric:<name>`, plus `subject:<slug>` for customers and co-founders. When I recall, I match all of them strictly, so Kirana Cloud's revenue is never compared with MediLoop's:

```python
query = f"What did {c.founder} of {c.company} say about {what}?"
recalled = self._timed("recall", self.ledger_bank, query, lambda: self.memory.recall(
    self.ledger_bank, query, tags=self._claim_tags(c), match_all=True))
```

`match_all=True` becomes `tags_match="all_strict"` in the Hindsight client. The natural-language query still matters, because it ranks results semantically, but the tags guarantee the boundaries.

**The ledger bank stores text as written.** Hindsight can extract facts from what you retain, which is great for understanding but wrong for a ledger. I configure the ledger bank so each claim is stored as-is. I checked that the metadata comes back exactly as I stored it, which means the comparison code works on real numbers rather than on a summary of them.

## Bank two: the brain (judgement)

The brain bank gets the full meeting transcripts and the analyst's notes, with Hindsight's normal extraction switched on. Hindsight builds an entity graph from them, linking founders, companies and customers, and consolidates observations over time. Then `reflect` can answer the fuzzy questions:

> "How has Kirana Cloud's story changed over time, and how reliable is the founder?"

No tag filter could answer that. It needs synthesis across many meetings, and that's what the brain bank is for.

## Memory that cleans up its own input

One more problem: founders don't name things consistently. The first meeting says "my co-founder Arjun Nair", a later one says "Arjun is advising us part-time". If the second claim gets the key `cofounder/arjun` and the first one `cofounder/arjun-nair`, the most important change in the dataset goes unnoticed.

The fix was to ask memory itself which names it already knows before checking a claim:

```python
def canonical_subject(self, c: Claim) -> str:
    """Map "Arjun" -> "Arjun Nair", "Blinkmart" -> "BlinkMart" using names already in memory."""
    query = f"{c.company} {METRICS[c.metric]} {c.subject}"
    tags = ["kind:claim", f"metric:{c.metric}"]
    if c.metric == "cofounder":
        tags.append(f"company:{slug(c.company)}")
    recalled = self._timed("recall", self.ledger_bank, query,
                           lambda: self.memory.recall(self.ledger_bank, query, tags=tags, match_all=True))
    new = slug(c.subject or "")
    known = {p.subject for p in self._claims_from(recalled) if p.subject}
    for name in sorted(known, key=len, reverse=True):
        old = slug(name)
        if old == new or old.startswith(new + "-") or new.startswith(old + "-"):
            return name
    return c.subject or ""
```

Co-founder lookups stay inside one company. Customer lookups deliberately don't, which leads to my favourite result.

## The cross-pipeline recall

Customer names are tagged across every company in the pipeline. So one recall, *"Which startups claimed BlinkMart as a customer?"*, returns claims from three different startups. Receipts then writes:

> BlinkMart is also claimed by 2 other startups. Kirana Cloud said *paying* on 14 January, but by 3 March it was *"pilot"*. MediLoop says *paying* (since 28 January). At least one startup has already walked this logo back.

An analyst juggling forty companies would never cross-reference that by hand. With exact tags in the ledger, it's a single query.

## Before and after

I ran the same 8 April meeting both ways.

**Without memory:** *"Kirana Cloud shared 5 metrics. Nothing in this conversation looks inconsistent."*

**With both banks:** three flagged changes (the ARR/MRR revenue drop, the co-founder becoming an advisor, the team shrinking from 20 to 14), each with a dated receipt, plus a trust score for the founder that drops as unexplained changes pile up.

## What I'd tell someone starting out

1. **Decide which questions need exact answers.** Those go in a store-as-written bank with metadata and strict tags. Everything else can use extraction.
2. **Put the event time in `timestamp`.** It's free, and it makes every memory citable.
3. **Tag with your join keys.** Company, metric and subject were my join keys. Strict tag matching turned recall into something as dependable as a database lookup, while keeping semantic ranking.
4. **Let memory normalise its own inputs.** Recalling known names before writing new ones stopped the same person being split into two.
5. **Admit what memory can't decide.** A changed number isn't proof of anything. Receipts surfaces the change and the question to ask, and the human decides.

If you're designing an agent that has to be right about facts *and* thoughtful about patterns, read the [Hindsight docs](https://hindsight.vectorize.io/) with both in mind, and see what [agent memory](https://vectorize.io/what-is-agent-memory) means beyond a vector store. For me, two banks with two jobs is what made the whole thing work.
