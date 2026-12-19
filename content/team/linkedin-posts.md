# LinkedIn posts for teammates

Each person posts their own. Replace https://github.com/kvsshashank0904-design/receipts. Then:
1st comment = your article link. 2nd comment = "Try Hindsight here: https://github.com/vectorize-io/hindsight". Tag Code.in.

---------------------------------------------------------------- MEMBER 2 (memory banks article)
One memory bank couldn't answer both questions my agent needed.

"What number did the founder say on 3 March?" needs the exact fact back.
"Is this founder reliable?" needs judgement across months.

So Receipts uses two Hindsight agent memory banks:

→ Ledger: one claim per memory, stored as written, with metadata, strict tags and the date it was said as the timestamp.
→ Brain: full transcripts, entity graph, reflect.
→ Recall known names first, so "Arjun" and "Arjun Nair" stay one person.
→ One tagged recall found 3 startups claiming the same customer.

Without memory: "nothing looks inconsistent."
With it: 3 flagged changes, each with a receipt.

Code: https://github.com/kvsshashank0904-design/receipts

#AIAgents #AgentMemory #Hindsight #LLM

---------------------------------------------------------------- MEMBER 3 (learning loop article)
The fastest way to kill an alerting tool: show the same false alarm twice.

In Receipts, the analyst's verdicts are stored in Hindsight agent memory, not in the UI:

→ "Explained" → the same alert is greyed out next time, quoting your note.
→ Explained but got worse → it comes back as high severity.
→ Confirm one team-size alert as real → team-size alerts on every company get raised to high.
→ Each explanation becomes a Hindsight directive, so reflect memos take it into account.

Before: every run starts from zero.
After: the agent gets quieter where you trust it and louder where you don't.

Code: https://github.com/kvsshashank0904-design/receipts

#AIAgents #AgentMemory #Hindsight #AIMemory

---------------------------------------------------------------- MEMBER 4 (multi-agent + testing article)
Our three agents barely message each other. They share a memory instead.

Receipts runs as Listener, Detective and Scribe on Band, all backed by one Hindsight agent memory.

→ Handoffs are just an ID. The facts live in memory, not in chat.
→ A verdict the Scribe saves changes what the Detective flags next week.
→ All 3 agents are tested in one process with a faked platform.
→ The only LLM step is extraction, so we scored it alone: 98% precision, 95% recall with a 4B local model.

No summaries of summaries. No lost context.

Code: https://github.com/kvsshashank0904-design/receipts

#AIAgents #MultiAgent #Hindsight #AgentMemory
