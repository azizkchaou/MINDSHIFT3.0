# Using ChatGPT on this project

ChatGPT can't see the repo, so give it the context by hand.

## Files to upload in the chat
1. `AGENTS.md`: the full project context (challenge, scoring, dataset, data traps, early findings).
2. `Cahier_des_charges_MindShift3.0_GDSC_FR.pdf`: the official brief.
3. `data/sample_latest_snapshot.csv`: 165 rows (the latest snapshot, all output lengths). It's light enough for ChatGPT's data analysis. Upload the full `master_environmental_dataset.csv` (75 MB) only if you need trends over time.

## Prompt to paste (ideation)

```text
We are a student team at MindShift 3.0, a 24-hour hackathon on AI and
environmental sustainability. The attached AGENTS.md and the PDF describe the
challenge, the jury scoring and the dataset. The attached CSV is a sample of the
dataset (one daily snapshot).

Act as a critical hackathon coach and a data scientist.

1. Using the dataset's real columns, propose 6 solution ideas that are genuinely
   different. For each one, give:
   - the target user and the decision they make today without seeing its
     environmental cost
   - what our tool changes
   - the baseline and the success metric, with a rough number from the data
   - the 2-minute live demo
   - the main risk in 24 hours
2. Score each idea against the jury rubric in AGENTS.md (out of 100) and explain
   your scores.
3. Point out ideas that are just an obvious "dashboard of the data", and push for
   originality.
4. Respect the data traps listed in AGENTS.md: the Intelligence Index rebase,
   the "84%" strings, the uneven coverage of output lengths.

Don't write code yet.
```

## Prompt to paste (challenge our idea)

```text
Here is our chosen idea: <describe it>.
Play a tough hackathon jury member. Give us the 8 hardest questions you'd ask,
the weakest assumption in our baseline, and what in the data could contradict
our claim. Then suggest the smallest version we can build and demo in 24 hours.
```

## Bringing answers back
Paste useful conclusions (the chosen idea, stack, decisions) into the **Status** section of `AGENTS.md`. Then Codex, Claude and ChatGPT all work from the same context.
