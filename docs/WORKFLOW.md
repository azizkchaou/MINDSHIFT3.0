# How we work: 2 people, 24 hours

## Golden rules
1. **`AGENTS.md` is the single source of truth.** Every decision (the idea, the stack, the metric, the baseline) goes into its **Status** section. Claude, Codex and ChatGPT all read from it.
2. **Never push directly to `main`.** Work on your own branch and merge through a small PR.
3. **Merge often:** at least every 2–3 hours. A big merge at hour 20 is the main thing that kills hackathon teams.
4. **`main` must always run.** Before merging, run `pytest` and launch the app once.

## Branches
```
main                  always demo-able
aziz/<topic>          e.g. aziz/data-pipeline
firas/<topic>         e.g. firas/ui
```

```powershell
git switch main; git pull
git switch -c aziz/<topic>
# ...work, commit small and often...
git push -u origin aziz/<topic>
gh pr create --fill
```
The other person reviews the PR quickly: skim it, run it, approve. Use squash-merge.

## Splitting the work
Split so that you rarely touch the same files:

| Person A: data & engine | Person B: product & story |
|---|---|
| `src/mindshift/` (logic, metrics, baseline comparison) | `app/` (UI, demo flow) |
| Results table for the README and slides | Slides, demo script, demo video |
| Tests | README, declaration of external data |

The **contract** between the two is the set of function signatures in `src/mindshift/`. Agree on them early and write them into `AGENTS.md`. Then B can build the UI on stub data while A builds the real logic.

## Using Claude side by side
- Each person runs their own Claude Code session on their own branch.
- For parallel work on one machine, use separate git worktrees, so two sessions never edit the same checkout.
- Run `/jury-review` on the idea, the demo and the slides at every milestone.

## Timeline (adjust to the real deadline)
| Hours | Goal |
|---|---|
| 0–2 | Understand the problem, brainstorm, **choose the idea**, define the baseline and metric, update `AGENTS.md` |
| 2–4 | Agree on the contract (functions and data); both branches start |
| 4–12 | Build the end-to-end flow (ugly but working) |
| 12–16 | Real results compared with the baseline; first `/jury-review` of the demo |
| 16–20 | Polish the UI, write the README, build the slides |
| 20–22 | Record the demo video, make the repo public, final `/jury-review` |
| 22–24 | Rehearse the pitch, Q&A prep |

## Before submission
- [ ] README complete, with run instructions that work on a fresh clone
- [ ] `requirements.txt` and `LICENSE` present
- [ ] App launches with one command
- [ ] Demo video link in the README
- [ ] Slides submitted
- [ ] Declaration of external data and AI tools in the README
