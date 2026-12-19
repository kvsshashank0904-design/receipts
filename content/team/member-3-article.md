# I Taught My Agent to Stop Repeating Alerts With Hindsight

Every alerting system has the same failure mode. It raises a flag, a human looks at it, decides it's fine, and next week the same flag comes back. After the third time, the human stops reading flags.

Receipts, an agent that tracks the claims startup founders make to investors, was heading straight for that trap. It flags a change in a founder's story with the earlier quote and date as a receipt: revenue going down, a paying customer becoming a pilot, a co-founder becoming an "advisor". Those flags are useful the first time. The question that shaped my part of the project was: **what should happen the second time?**

My answer was to treat the analyst's verdicts as memory, stored in [Hindsight](https://github.com/vectorize-io/hindsight) next to the founder's claims, so the agent behaves differently because of what the human told it before.

## Three buttons

Every red card in Receipts has three buttons:

- **Real**: this is a genuine red flag.
- **Explained**: the founder gave a good reason, which the analyst types in.
- **Noise**: a false alarm.

Clicking one doesn't just update the screen. It writes a memory:

```python
fb = Feedback(
    flag_kind=flag.kind,
    claim_key=flag.claim.key,
    company=flag.claim.company,
    metric=flag.claim.metric,
    verdict=verdict,
    note=note.strip(),
    flagged_value=flag.claim.value,
    given_on=today or flag.claim.said_on or date.today().isoformat(),
)
self.ledger.remember_feedback(fb, flag)
```

`remember_feedback` retains the verdict in the ledger bank, tagged with `kind:feedback`, the company, the metric and the verdict. That way the Detective can recall exactly the verdicts that apply to the claim in front of it. It also retains a plain-English version in a second bank that Hindsight's `reflect` reasons over.

## Rule one: explained alerts are not raised again

Before raising an alert, the Detective recalls the analyst's past verdicts for that company and metric. If a matching alert was explained, and the new number is no worse than the one the analyst accepted, the alert is shown greyed out instead of red:

```python
if fb.verdict in ("explained", "noise"):
    not_worse = (
        fb.flagged_value is None or f.claim.value is None
        or f.claim.value >= fb.flagged_value * 0.95
    )
    if not_worse:
        f.state = FlagState.SUPPRESSED
        label = "explained" if fb.verdict == "explained" else "a false alarm"
        f.memory_note = (f"Not raised again: you marked this as {label} on {fb.given_on}"
                         + (f' ("{fb.note}")' if fb.note else "") + ".")
        return
```

In the demo data, a founder's team goes from 20 people to 14. The analyst marks it *Explained: "Support team outsourced to a partner in Indore."* When the meeting is checked again, the card is grey and reads:

> Not raised again: you marked this as explained on 2026-04-08 ("Support team outsourced to a partner in Indore").

It's quoting the analyst's own words back, months later if needed, because they live in memory and not in the UI.

## Rule two: "explained" is not a free pass

Suppressing everything that was ever explained would be dangerous. Founders can explain a dip and then dip further. So the same check has a second branch:

```python
f.memory_note = (f"You accepted an explanation on {fb.given_on}, but it got worse since "
                 f"({show(f.claim.metric, fb.flagged_value)} → {show(f.claim.metric, f.claim.value)}).")
f.severity = Severity.HIGH
```

In the demo, revenue drops from ₹40 L to ₹35 L a month in April. Suppose the analyst accepts the founder's explanation. In May revenue is ₹25 L, and the alert comes back as high severity with that note. It's what an experienced partner would say: *"We let that go last time, and it got worse."*

## Rule three: learn what the analyst cares about

Confirmed red flags tell the agent something about the analyst, not just the founder. Receipts counts which metrics the analyst has confirmed as real problems, and raises medium-severity alerts on those metrics to high, **for every company**:

```python
if focus.get(f.claim.metric, 0) >= 1 and f.severity == Severity.MEDIUM:
    f.severity = Severity.HIGH
    f.memory_note = (f"Raised to high: you confirmed {focus[f.claim.metric]} earlier "
                     f"{LABELS[f.claim.metric].lower()} alert(s) as real problems.")
```

After the analyst confirms one team-size alert as real, a team shrinking at a different startup shows up red instead of amber, with the reason attached. There's a test for exactly this case.

## Rule four: explanations shape the reasoning too

The flags are rule-based on purpose, but Receipts also writes trust memos using Hindsight's `reflect`. For those, an accepted explanation should count. So every "Explained" verdict also becomes a Hindsight **directive** on the reasoning bank:

```python
if fb.verdict == "explained":
    directive = (f"When judging {fb.company}'s reliability, treat the change in "
                 f"{METRICS[fb.metric].lower()} flagged on {flag.claim.said_on} as explained: {fb.note}")
```

The founder's trust score works the same way. An unexplained high-severity flag costs 12 points, an explained one only 2, and a confirmed one 18.

## Before and after

Same meeting, analysed twice:

| | First time | After the analyst's verdict |
|---|---|---|
| Revenue drop | 🔴 high | 🔴 high (not reviewed yet) |
| Co-founder now an advisor | 🔴 high | 🔴 high |
| Team 20 → 14 | 🟠 medium | ⚪ "Not raised again", with the analyst's note |
| Founder trust | drops 6 points | drops 2 points for this change |

Without memory there's no "after". Every run starts from zero, and so does the analyst's patience.

## What I learned

1. **Verdicts are data.** If the human's judgement lives in UI state, the agent forgets it on refresh. Retaining it is what made the agent improve between sessions.
2. **Store the value that was accepted.** `flagged_value` is what makes "got worse" detectable. A verdict without the number it applied to can only switch an alert off.
3. **Suppress, don't delete.** Greyed-out alerts with a reason build trust. Silently hiding them would not.
4. **Learn about the user, not only the subject.** The cross-company priority boost came from a single counter over recalled verdicts, and it's the behaviour that feels most like a colleague.
5. **Keep the rules auditable.** Every behaviour change has a sentence attached explaining why. When an agent changes its mind, people need to see the reason.

If you're building an agent that people give feedback to, start with the [Hindsight docs](https://hindsight.vectorize.io/) and think about where that feedback should live. Read what [agent memory](https://vectorize.io/what-is-agent-memory) can be beyond chat history. The model didn't make Receipts feel smarter over time. Remembering what its user told it did.
