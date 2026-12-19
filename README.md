# 🧾 Receipts

**An investment-diligence agent that remembers every claim a founder ever made, and notices when the story changes.**

▶️ **[Watch the 3-minute demo](https://youtu.be/5PRA-Q8fPcc)** · 📝 **[Read the write-up](https://dev.to/shashank_kvs/40-lakh-mrr-became-42-crore-arr-hindsight-remembered-f95)** · 💬 [LinkedIn post](https://www.linkedin.com/feed/update/urn:li:activity:7540003560495722496/)

A VC analyst meets the same startup four to six times before investing, and juggles forty other startups
at the same time. Founders' numbers drift between meetings. Sometimes there's a good reason; sometimes there isn't.
A *customer* becomes a *pilot*. ₹40 L MRR turns into "₹4.2 crore ARR", which works out to ₹35 L a month.
A co-founder quietly becomes an "advisor". Nobody re-reads three months of notes before every call, so
these changes slip through.

Receipts reads each meeting, stores every claim in [Hindsight](https://github.com/vectorize-io/hindsight)
agent memory with the date it was said, and in the next meeting puts the **receipt** next to anything that
changed: the founder's exact earlier words and the date they said them.

```
🔴 Monthly revenue went down
   ₹40.0 L on 2026-03-03 → ₹35.0 L now (-12%). Stated as "₹4.2 crore ARR", which is ₹35.0 L a month.
   🗣️ Today (2026-04-08): "We're at about ₹4.2 crore ARR today."
   🧾 2026-03-03: "We crossed ₹40 lakh MRR last month."
   ❓ Ask next: What happened to monthly revenue since 2026-03-03?
```

Without memory, an assistant reads the same meeting and says *"nothing in this conversation looks inconsistent."*
With memory, it finds three changes, each with a receipt.

| Memory off | Memory on |
|---|---|
| ![memory off](docs/screenshots/1-memory-off.jpg) | ![memory on](docs/screenshots/2-memory-on-receipts.png) |

| It learns from the analyst | Try to fool it |
|---|---|
| ![not raised again](docs/screenshots/3-learned-not-raised-again.png) | ![live statement caught](docs/screenshots/4-try-to-fool-it.png) |

---

## What it catches

| Change in the founder's story | Example from the demo data | Rule |
|---|---|---|
| Revenue went down, even when the unit changed (ARR vs MRR, lakh vs crore, $ vs ₹) | ₹40 L MRR → "₹4.2 crore ARR" | normalise, then compare with tolerance |
| A customer was downgraded | BlinkMart: *paying* → *pilot* → *early conversations* | status ladder |
| A co-founder's role changed | Arjun: *runs engineering* → *advising part-time* | status ladder |
| Total capital raised went down | ₹8 Cr raised → "₹6 Cr so far" | a cumulative number can't fall |
| Runway doesn't add up | 18 months in Jan → 20 months in May, with no new money raised | runway minus elapsed months, with slack |
| Churn story changed | "under 2%" → "around 6%" | ratio + absolute threshold |
| Growth too good to be true | > 80% a month, compounded | monthly-equivalent growth |
| **The same customer is claimed by several startups** | 3 startups say BlinkMart pays them, and one already walked it back | recall that customer's entity across the whole pipeline |

Honest founders stay green: GreenGrid's numbers move in every meeting and it still scores **100/100**.

## It learns from the analyst

Every red card has three buttons: **Real** (a confirmed red flag), **Explained** (with the founder's reason), and **Noise** (a false alarm).
Each verdict is **retained in Hindsight** and changes what Receipts does next time.

1. **Explained changes are not raised again.** If you mark "Team went 20 → 14" as *"support outsourced to Indore"*,
   the next time that alert would fire it is shown greyed out instead:
   *"Not raised again: you marked this as explained on 2026-04-08 ("support outsourced to Indore")."*
2. **Explained but got worse → escalated.** If you accepted an explanation for a revenue dip and revenue
   falls further, the alert comes back as high severity with *"you accepted an explanation… but it got worse since"*.
3. **It learns what you care about.** After you confirm a team-size alert as a real problem, medium-severity
   team-size alerts **on any company** are raised to high.
4. **The founder's trust score changes.** Unexplained flags lower it, accepted explanations barely do,
   and confirmed red flags lower it the most.
5. **Explanations become Hindsight directives**, so `reflect` answers ("how reliable is this founder?")
   take them into account as well.

## How Hindsight memory is used

Receipts uses two memory banks for each fund:

| Bank | Mode | What's in it | Why |
|---|---|---|---|
| `<prefix>-ledger` | `chunks`: stored as written | one memory per **claim**, **flag** and **analyst verdict**, with structured `metadata` and `tags` (`kind:claim`, `company:kirana-cloud`, `metric:monthly_revenue`, `subject:blinkmart`) and the date it was said as the `timestamp` | recall returns exact receipts that code can compare. The LLM never decides whether two numbers differ |
| `<prefix>-brain` | default extraction | full meeting transcripts, analyst notes, directives | Hindsight builds its entity graph and observations, and `reflect` reasons across everything |

| Moment | Hindsight call |
|---|---|
| A claim is heard | `retain(ledger, sentence, timestamp=said_on, metadata={"claim": …}, tags=[…], entities=[company, founder, customer])` |
| Check a new claim | `recall(ledger, "What did Rohan Mehta of Kirana Cloud say about monthly revenue?", tags=[…], tags_match="all_strict")` |
| Cross-pipeline check | `recall(ledger, "Which startups claimed BlinkMart as a customer?", tags=["metric:named_customer", "subject:blinkmart"])` |
| Normalise names | `recall` known subjects, so "Arjun" maps to "Arjun Nair" and "Blinkmart" to "BlinkMart" |
| Analyst verdict | `retain(ledger, verdict)` + `retain(brain, note)` + `create_directive(brain, …)` |
| Trust memo / "Ask Receipts" | `reflect(brain, "How has Kirana Cloud's story changed…?")` |

```python
# receipts/ledger.py: every flag is backed by memories recalled from Hindsight
def past_claims(self, c: Claim) -> list[Claim]:
    query = f"What did {c.founder} of {c.company} say about {METRICS[c.metric]}?"
    recalled = self.memory.recall(self.ledger_bank, query, tags=self._claim_tags(c), match_all=True)
    return [p for p in self._claims_from(recalled) if p.said_on < c.said_on and p.key == c.key]
```

Every Hindsight call is traced and shown in the UI under **Show every memory call**: which operation,
which bank, the query, how many results came back, and how long it took.

## Architecture

```mermaid
flowchart LR
    T[Meeting transcript] --> L[Listener<br/>LLM claim extraction]
    L --> N[Normalise<br/>₹/$, lakh/crore, ARR→MRR]
    N --> D[Detective<br/>deterministic rules]
    D <-->|recall receipts| H[(Hindsight<br/>ledger bank)]
    D --> F[Flags + receipts]
    F -->|retain claims, flags| H
    A[Analyst verdict] --> S[Scribe]
    S -->|retain verdict + directive| H
    S -->|retain notes| B[(Hindsight<br/>brain bank)]
    T -->|retain transcript| B
    B -->|reflect| M[Trust memo / Ask Receipts]
```

The three roles also run as **three collaborating agents on [Band](https://www.band.ai)**:
`@Listener` extracts the claims and hands them to `@Detective`, which recalls receipts and posts the flags to
the room. The analyst replies to `@Scribe` (`explained 2 support was outsourced`), and the Scribe retains the verdict
and writes `reflect` memos. All three share one Hindsight-backed engine, so a verdict the Scribe saves changes
what the Detective flags next time.

## Run it

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env      # fill in HINDSIGHT_URL / HINDSIGHT_API_KEY / GROQ_API_KEY
.venv\Scripts\python.exe -m streamlit run app.py
```

Demo flow, about 2 minutes:

1. Sidebar: **Load history into memory** (all meetings before 8 April).
2. Analyse the **8 April Kirana Cloud** call with memory **OFF**: "nothing looks inconsistent".
3. Turn memory **ON** and analyse it again: three red cards appear, each with a receipt.
4. Mark *Team size went down* as **Explained**, then analyse again: the card is grey with *"Not raised again"*.
5. Load the rest, open **12 May**: the revenue drop is worse than the explained one, and the runway doesn't add up.
6. **Try to fool it**: type a founder statement and see it checked against everything they've said before.

Self-hosted Hindsight instead of Cloud:

```powershell
docker run -d --name hindsight -p 8888:8888 -p 9999:9999 -e HINDSIGHT_API_LLM_PROVIDER=groq -e HINDSIGHT_API_LLM_API_KEY=<groq key> -v hindsight-data:/home/hindsight/.pg0 images.hindsight.ai/hindsight:latest
```

Then set `HINDSIGHT_URL=http://localhost:8888`.

Other entry points:

```powershell
.venv\Scripts\python.exe -m scripts.demo --offline        # whole story in the terminal, no keys needed
.venv\Scripts\python.exe -m scripts.eval_extraction       # score the LLM Listener against reviewed claims
.venv\Scripts\python.exe -m pytest -q                     # 25 tests, no network
.venv\Scripts\python.exe -m receipts.agents.band_agents   # Band agents (needs agent_config.yaml)
```

## Design decisions

- **The LLM extracts and code judges.** Claim extraction is the only step that needs an LLM. Comparing ₹40 L with
  "₹4.2 crore ARR" is arithmetic, so it's done in code. That way every flag can be explained line by line.
- **No receipt, no flag.** A flag must cite an earlier dated quote. This prevents hallucinated accusations,
  which matters when the output is "this founder may be misleading you".
- **Memory is the source of truth.** Comparisons only see claims recalled from Hindsight, never in-process
  state, so the agent works the same after a restart and the analyst's verdicts carry across sessions.
- **The closed metric list is deliberate.** It covers nine metrics that VCs actually diligence. A small list keeps extraction
  reliable and makes the comparison rules exact.
- **Graceful degradation.** If the LLM is down, rule-based extraction takes over. Without Hindsight, an
  in-process memory with the same interface keeps tests and rehearsals working.

## Project layout

```
receipts/
  models.py      Claim, Flag, Feedback
  normalize.py   ₹/$, lakh/crore/k/M, ARR→MRR
  extract.py     Listener: LLM / reviewed-cache / rules extractors
  memory.py      Hindsight client wrapper + local stand-in
  ledger.py      everything stored in / recalled from Hindsight
  detective.py   contradiction rules + learning from verdicts
  engine.py      pipeline, trust score, reflect
  agents/band_agents.py   Listener, Detective, Scribe on Band
app.py           Streamlit UI
data/transcripts 11 meetings, 3 startups, Jan–May 2026 (synthetic)
data/claims_gold.json   reviewed extractions (also the eval set)
```

## Limitations

- The demo data is synthetic: three fictional startups and fictional customers.
- Extraction quality depends on the LLM. `scripts/eval_extraction.py` measures it against the 60 reviewed claims:
  even a small local model (`qwen3:4b-instruct` on a laptop) scored 98% precision / 95% recall.
- Rules cover nine metrics. Claims outside them (for example "NPS is 70") are not tracked yet.
- A changed number is not proof of dishonesty. Receipts surfaces changes and the questions to ask; the analyst decides.

## Team content

Each team member published their own write-up and posts about Receipts.

| Member | Article | LinkedIn | Reddit |
|---|---|---|---|
| Shashank K.V.S | [Dev.to](https://dev.to/shashank_kvs/40-lakh-mrr-became-42-crore-arr-hindsight-remembered-f95) | [Post](https://www.linkedin.com/feed/update/urn:li:activity:7540003560495722496/) | [r/aiagents](https://www.reddit.com/r/aiagents/s/HY5jPtotaQ) |
| Member 2 | _to add_ | _to add_ | _to add_ |
| Member 3 | _to add_ | _to add_ | _to add_ |
| Member 4 | _to add_ | _to add_ | _to add_ |

Demo video: https://youtu.be/5PRA-Q8fPcc

## Links

- Hindsight: [GitHub](https://github.com/vectorize-io/hindsight) · [Docs](https://hindsight.vectorize.io/) ·
  [What is agent memory?](https://vectorize.io/what-is-agent-memory)
- Band: [band.ai](https://www.band.ai) · [docs](https://docs.band.ai)
