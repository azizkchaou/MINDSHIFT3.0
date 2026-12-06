# GreenFlow Revision 4: AI Wrapped driven by an agent

Approved 2026-12-06. Builds on the main design and Revisions 1–3.

## Why
Wrapped used the AI once, as a classifier (label each conversation), then a fixed formula wrote the cards.
The jury should see an agent that **investigates** your history, not a dashboard of the CSV.

## What changes
Two agents now run on a Wrapped with consent:

1. **Labeller** (unchanged): labels every conversation in batches of 50 (task, length needed, need level, input size).
2. **Analyst** (new): a bounded tool loop, at most `analyst.MAX_STEPS = 8` calls. Each turn it returns one JSON
   action; the engine runs it and sends back the result, tagged `r1`, `r2`, …

| Tool | What the engine returns |
|---|---|
| `top_conversations(by, n)` | heaviest conversations (energy / carbon / water): title, model, tokens, labels, actual and smart footprint |
| `read_conversation(id)` | first message, labels, model used, the lighter pick and the saving |
| `relabel(id, labels, reason)` | the Analyst corrects the Labeller on a conversation it has read; the engine re-picks and re-prices it (all totals follow) |
| `pattern(model_contains, need_level, length)` | how many conversations match, their share of your energy, what a lighter pick saves on them |
| `finish(findings, next_time)` | ends the loop |

`finish` gives up to 3 **findings** (headline + detail) and one **Next time** rewrite: one of your real prompts,
rewritten in the Say Less style, with the labels it needs. The engine picks the model for it and prices the saving.

## The rule that keeps it defensible: AI understands, code calculates
- The Analyst sees the numbers in tool results, but its text may only cite them through placeholders such as
  `{r3.share_pct}` or `{r2.saved_pct}`. Code fills them from the stored results.
- A finding with an unknown placeholder, or with a raw figure plus a unit (`12 Wh`, `40%`, `3 g`…), is dropped.
- A relabel goes through `StepLabels` validation and the same `find_models` rule as the Planner (3 points of the best).
- Bad JSON twice, or an error: the Analyst stops, the log says so, and the formula cards are shown as before.
- Every call's footprint (Labeller + Analyst) is priced from the dataset and shown on "How we counted".

## API
`POST /api/wrapped` keeps its fields and adds `cards.findings: [{headline, detail}]`,
`cards.next_time: {title, original, say_less_prompt, model, saved_pct} | null` and `agent_log: AgentEvent[]`
(`agent` gains `labeller` and `analyst`). Without consent no agent runs: `findings` is empty, `next_time` null.

## Interface
While `/api/wrapped` runs, the agent cards (Labeller, Engine, Analyst) work; the real log is then replayed line by
line, as on the Planner, before the cards. New cards: **What the Analyst found** and **Next time**.

## Cost
6–10 Gemini calls instead of 3: ~20–40 s on the demo export. The live log covers the wait.
Runs differ a little (the agent chooses what to look at); rehearse on the demo export.
