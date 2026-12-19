# Submission kit

## One-line pitch
Receipts is an investment-diligence agent that remembers every claim a founder makes. When the story changes,
it shows the founder's earlier words and the date they said them, and it learns from the analyst's verdicts.

## Short description (for the submission form)
VC analysts meet a startup 4–6 times before investing while tracking dozens of others, and founders' numbers drift
between meetings. Receipts extracts every factual claim from each meeting transcript (revenue, customers, team,
funding, runway, churn, named customers, co-founders). It stores the claims in Hindsight with the date they were said,
and in later meetings it flags anything that changed, with the earlier quote and date as the receipt. It catches
unit tricks (₹40 L MRR vs "₹4.2 Cr ARR"), customer downgrades, co-founder exits, runway that doesn't add up, and the
same customer being claimed by several startups. Analyst verdicts (real / explained / false alarm) are retained, so
explained alerts aren't raised again, explanations that get worse are escalated, and priorities adapt. It runs as a
Streamlit app and as three collaborating Band agents (Listener, Detective, Scribe) that share one Hindsight memory.

## How Hindsight memory is used (paste into the form)
- **Two banks for each fund.** `-ledger` holds one memory per claim, flag and analyst verdict, each with structured
  metadata, tags (`company:`, `metric:`, `subject:`) and the date it was said as the retain `timestamp`.
  `-brain` holds full transcripts and analyst notes, so Hindsight's entity graph, observations and `reflect` can work across them.
- **retain:** every extracted claim (with entities for company, founder and customer), every raised flag, every analyst verdict,
  every transcript.
- **recall:** before judging a new claim, recall everything this founder said about the same fact
  (`tags_match="all_strict"`). Also recall a customer across the whole pipeline to find shared-customer claims, and
  recall known names to normalise "Arjun" to "Arjun Nair".
- **reflect:** trust memos and "Ask Receipts" questions over the brain bank.
- **directives:** each "explained" verdict becomes a directive, so later `reflect` answers take the context into account.
- **The learning loop:** analyst verdicts are recalled before raising an alert. Explained alerts are suppressed,
  alerts that got worse are escalated, and metrics the analyst confirms are prioritised across all companies.
- **Before/after:** with memory off, the 8 April meeting gives "nothing looks inconsistent". With memory on, it gives 3 flagged
  changes, each with a dated receipt.

## Checklist: what's done, what you do

| Item | Status | Who |
|---|---|---|
| Working app + Band agents + tests | ✅ done (`hindsight-hackathon/`) | — |
| README with Hindsight explanation | ✅ `README.md` | — |
| Article draft | ✅ `content/article.md` (4 screenshots in `docs/screenshots/`, already placed) | you: read it, publish on Medium/Dev.to/Hashnode. When pasting, upload the 4 images where the `![...]` lines are, or replace `kvsshashank0904-design` once the repo is public |
| Title options | ✅ `content/titles.md` | each teammate picks a different one |
| LinkedIn post | ✅ `content/linkedin_post.md` | post it; article link as first comment; Hindsight repo link as a comment; tag Code.in |
| Reddit | — | post the article link to r/aiagents (or r/llmdevs, r/sideproject, r/aimemory) |
| Video script | ✅ `content/video_script.md` | record your screen (OBS), send me the raw file, I'll edit it |
| Thumbnail prompt | ✅ `content/thumbnail_prompt.md` | run it in Gemini (Nano Banana) with a teammate's photo |
| YouTube | — | upload the edited video publicly with the thumbnail |
| GitHub repo | — | create the repo and push (I can do the git part once you say so) |

**Never write the word "hackathon"** in the article, post, hashtags, video title or description.
