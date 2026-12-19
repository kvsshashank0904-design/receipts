# Reddit posts for teammates (mandatory for everyone)

**How to post (2 minutes):**
1. Publish your article first (Dev.to is easiest), then copy its link.
2. Open the subreddit link for your member number below → **Create post** → choose **Text** (not Link).
3. Paste the title and the body. Replace `<YOUR ARTICLE LINK>` with your article's link.
4. Leave "Add link" empty: the links are in the body, so Reddit's spam filter is less likely to remove it.
5. Click **Post**, then send the post's link (copy it from the address bar) to the team lead.

**If Reddit says "Rate limit exceeded":** wait the minutes it says, then click Post once.
**If it says "removed by Reddit's filters":** it still has a link you can send, but also post the same text in r/SideProject.
**Never write "hackathon"** anywhere in the post.

---------------------------------------------------------------- MEMBER 2 → https://www.reddit.com/r/LLMDevs/submit
**Title**
```
Two Hindsight memory banks for one agent: one for exact facts, one for judgement
```
**Body**
```
I worked on Receipts, an agent that remembers every claim a startup founder makes across meetings and shows the earlier quote when the story changes (e.g. "₹40L MRR" in March vs "₹4.2 Cr ARR" in April — a 12% drop hidden by a unit change).

The interesting part for me was the memory design. One bank couldn't answer both kinds of question:
- "What number did the founder say on 3 March?" needs the exact fact back, untouched.
- "Is this founder reliable?" needs judgement across months.

So we used two Hindsight banks:
- Ledger: one claim per memory, stored as written, with metadata, strict tags (company / metric / subject) and the date it was said as the timestamp. Recall with all-strict tag matching works like a lookup but still ranks semantically.
- Brain: full transcripts + analyst notes with normal extraction, so the entity graph and reflect can reason across everything.

Bonus: recalling known names before writing new ones keeps "Arjun" and "Arjun Nair" as one person, and one tagged recall found 3 startups claiming the same customer.

Write-up: <YOUR ARTICLE LINK>
Code: https://github.com/kvsshashank0904-design/receipts
Demo: https://youtu.be/5PRA-Q8fPcc

How do you split "facts" vs "understanding" in your agents' memory?
```

---------------------------------------------------------------- MEMBER 3 → https://www.reddit.com/r/AI_Agents/submit
**Title**
```
How we made an agent stop repeating the same alert: store the user's verdicts as memory
```
**Body**
```
Every alerting tool dies the same way: the same false alarm shows up twice and people stop reading.

In Receipts (an agent that flags when a startup founder's numbers change between meetings), every red card has three buttons: Real / Explained / Noise. Each verdict is stored in Hindsight memory, not in the UI, and the agent recalls it before raising an alert again:

- "Explained" → the same alert is shown greyed out next time, quoting your note back.
- Explained but the number got worse → it comes back as high severity ("you accepted an explanation, but it got worse").
- Confirm one team-size alert as real → team-size alerts on every company get raised to high. It learns what you care about.
- Each explanation also becomes a Hindsight directive, so reflect-based memos take it into account.

The key detail: store the value that was accepted along with the verdict. Without it, you can only switch alerts off, not notice when things get worse.

Write-up: <YOUR ARTICLE LINK>
Code: https://github.com/kvsshashank0904-design/receipts
Demo: https://youtu.be/5PRA-Q8fPcc

How do you feed user feedback back into your agents?
```

---------------------------------------------------------------- MEMBER 4 → https://www.reddit.com/r/SideProject/submit
**Title**
```
Our three AI agents barely message each other — they share one memory instead
```
**Body**
```
We built Receipts: an agent for investors that remembers every claim a founder makes and flags when the story changes, with the earlier quote and date as the "receipt".

It runs as three agents (Listener, Detective, Scribe) on Band, all backed by one Hindsight memory:
- Handoffs are just a meeting ID. The facts live in memory, not in chat, so nothing gets lost in a summary of a summary.
- A verdict the Scribe saves ("explained", "real") changes what the Detective flags next time, without the two ever talking.
- All three agents are tested in one process with a faked platform (25 tests, a couple of seconds).
- The only LLM step is claim extraction, so we scored it on its own against 60 reviewed claims: 98% precision / 95% recall, even with a 4B local model.

Write-up: <YOUR ARTICLE LINK>
Code: https://github.com/kvsshashank0904-design/receipts
Demo: https://youtu.be/5PRA-Q8fPcc

Would love feedback on the shared-memory approach vs passing messages between agents.
```
