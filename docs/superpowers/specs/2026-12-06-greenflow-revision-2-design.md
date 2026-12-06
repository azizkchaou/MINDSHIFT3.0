# GreenFlow: Revision 2 (quality first, split screen, any model)

Date: 2026-12-06. Builds on `2026-12-06-greenflow-design.md` and its Revision 1.

## Intent
GreenFlow first meets the user's goal at the quality the best model would give, then reaches that same result at a lower cost. It doesn't look for the greenest model. The user can override any step with any model and immediately sees what that changes.

## Goals
1. **Quality first.** For every step, only models that score within 3 points of the best model on that step's benchmark are eligible. Among them, the one with the lowest impact on the chosen priority wins.
2. **No questions screen.** The user types the request and gets the plan. The Planner reads how serious and how long the work is from the request itself.
3. **As many steps as useful.** The Planner adds a step only when it helps, with no fixed limit. A safety cap of 12 keeps the canvas readable.
4. **Split screen.**
   - **Left:** the workflow (React Flow).
   - **Right:** the world card. Its **flip** turns the card to show the same world under the chosen baseline, with the difference.
5. **Any model per step.** The step panel has a searchable list of every model at that step's length. Picking one recalculates the step through the engine and shows the difference against GreenFlow's pick: impact (Wh, g CO2, mL) and quality points, plus a "below the bar" warning if it's more than 3 points under the best model.

## Non-goals
- No new AI agents.
- No change to AI Wrapped.
- No change to the API shape beyond what is listed below.

## Anti-goals
- A pick that is visibly worse in quality than the best model for that step (more than 3 points below).
- Numbers invented in the interface. Every figure comes from the engine (`/api/evaluate`).

## Approaches considered (for "very close")
- **A, chosen by the user:** within 3 points of the best score, then the lightest model. Easy to say on stage, and the same rule for every task.
- **B:** within 5% of the best score. Adapts to benchmarks with low scores, but is harder to explain.
- **C:** the top 5 by quality, then the lightest. Simple, but on a sparse benchmark the top 5 can span 20 points.

## Backend changes
- **`engine._rows_and_threshold`:** threshold = best score in the pool − `QUALITY_MARGIN` (3.0) for every need level.
  - The pool is the same as today: models with an Intelligence Index score, at this length. When the input is large, the best score is taken among models that can read it.
  - `need_level` stays as a label (the Reviewer and the Assistant still talk about it), but it no longer moves the bar.
- **`agents.MAX_STEPS`: 6 → 12.**
  - Prompt: "Use as many steps as the work genuinely needs; never add a step that doesn't help."
  - The request may now carry its own constraints ("for an exam", "short answers"): the Planner turns them into labels and the Reviewer checks them. This is already the Reviewer's job.
- **Re-run `scripts/results_table.py`** and update the README results and the claims in `AGENTS.md` with the new numbers, whatever they turn out to be.

## Interface changes (`app/`)
- **No questions stage.** The request form (task, who you are) goes straight to `/api/plan`.
- **Priority:** a switch in the header (Energy / CO2 / Water), default Energy. Changing it re-runs `/api/evaluate`; the engine re-picks models for that priority.
- **Headline:** shows the saving on the chosen priority, not always CO2. This fixes the earlier remark.
- **Layout:** two panes. The workflow sits on the left, about 55% of the width. The world card sits on the right and keeps the cut-away landscape.
  - **Front of the card:** your plan's world, with its totals (± std).
  - **Flip:** a 3D card rotation to the back, which shows the world under the chosen baseline, with the baseline's totals and the difference ("Best single model uses +X Wh").
  - **The comparison selector** (the 3 baselines) and the scale buttons stay.
- **Step panel:**
  - a "Change model" searchable list (from `/api/models?length=`);
  - for the picked model: score, threshold, impact, and the difference against the recommended one;
  - a "Back to GreenFlow's pick" button.

## Calls I made (check them)
- The margin is a single constant (3 points) for all tasks.
- Safety cap of 12 steps.
- The priority defaults to Energy.
- The flip shows a single baseline, the one in the selector, not all three at once.
- To show the per-step difference, the interface keeps the recommended choice. The backend already returns score, threshold and impact for any model through `/api/evaluate`, so no new endpoint is needed.

## Left to the builder
Colours, the animation timing of the flip, and how to filter the model list.
