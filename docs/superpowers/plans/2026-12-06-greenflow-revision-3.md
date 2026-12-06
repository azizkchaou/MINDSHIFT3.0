# GreenFlow Revision 3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** balanced priority by default, an agents-at-work screen, a living world (factories, power lines, root water, endless motion), and a new node background.

**Architecture:**
- **Backend:** one new priority value and one sort key.
- **Interface:** a new `AgentsAtWork.jsx` stage, and a `World.jsx` landscape rewritten around CSS/SVG loop animations whose counts come from the engine's totals.

**Tech Stack:** Python/pandas/pytest; React + SVG + CSS animations.

**Spec:** `docs/superpowers/specs/2026-12-06-greenflow-revision-3-design.md`

## Global Constraints
- `Priority = Literal["balanced", "energy", "carbon", "water"]`. The default is `"balanced"` everywhere (API requests, `find_models`, `build_step`, `evaluate_workflow`).
- Balanced key = `energy/median(energy) + carbon/median(carbon) + water/median(water)`, with the medians over every catalog row at the step's length.
- No invented agent content. The waiting lines use fixed generic wording, and the replay uses the real `agent_log` only.
- `prefers-reduced-motion`: animations off, same counts.
- Branch: keep committing on `aziz/revision-2` (PR #6), since this builds directly on it.

## Review Focus
1. A length where a resource's median is 0 or NaN: the balanced key must not divide by zero (fall back to 1).
2. An `/api/plan` error during the agents screen: show the error and return to the form, so the user is not stuck on a spinner.
3. A huge scale (a class of 30 for a year): the particle counts are capped, so the browser stays smooth.
4. The Assistant returning `balanced`: accepted.
5. The flip card: the two faces animate independently and show the same units.

### Task 1: Balanced priority (engine + API)
**Files:** `src/mindshift/schemas.py`, `engine.py`, `api.py`, `agents.py` (AssistantReply and prompt), `tests/test_engine.py`, `tests/test_api.py`, `AGENTS.md`.
- [ ] **Failing tests:**
  - `test_balanced_is_default_and_picks_min_balanced_key`: `find_models(L("general"))` equals `find_models(L("general"), "balanced")`. The picked row has the minimum `balanced` value among the qualifying rows.
  - `test_balanced_handles_zero_median`: a catalog copy with water set to 0 gives finite values.
  - `test_plan_default_priority_is_balanced` (API): the request without a priority succeeds.
- [ ] **Implement:**
  - `PRIORITY_COLUMN["balanced"] = "balanced"`;
  - `_with_balanced(rows, cat)` adds the column using medians at that length;
  - `find_models` sorts with it;
  - the defaults in `find_models` / `build_step` / `evaluate_workflow` and the API models become `"balanced"`;
  - the Assistant `priority` Literal includes `balanced`.
- [ ] Run `pytest -q`, all green, then commit.

### Task 2: Agents at work (interface)
**Files:** create `app/src/AgentsAtWork.jsx`; modify `App.jsx`, `App.css`.
- [ ] **Stages:** `request → working → workflow`.
  - `working` renders `<AgentsAtWork log={null|agent_log} onDone={…} />`.
  - **While the log is null:** 3 agent rows (Planner, Engine, Reviewer) with generic text and a pulse.
  - **When the log arrives:** replay its lines at 500 ms each, then call `onDone` 700 ms after the last line, which switches to `workflow`.
  - **On error:** go back to `request` and show the error.
- [ ] **Priority:** remove the switch from the landing page and plan with `balanced`. The result screen switch gets a first option, `Balanced`.
- [ ] **Headline under Balanced:** "−X% energy · −Y% CO₂ · −Z% water" (big number = energy).
- [ ] **Verify:** `npm --prefix app run build`, then in the browser the sequence shows and then the result. Commit.

### Task 3: Living world
**Files:** rewrite `app/src/World.jsx` (keep the exports and props: `World({ totals, baseline, steps })`); modify `App.css`.
- [ ] **Scene:**
  - factories (2–3 buildings with chimneys) on the left, power lines with pylons running to the city and the tree;
  - the tree in the middle with roots, and an underground water lens around the roots (clip path);
  - the soil cut face below.
- [ ] **Counts from the shared units:**
  - `puffs = co2 / unit` (max 24) loop rising from the chimneys, `animation-delay` staggered;
  - `sparks = energy / unit` (max 30) travel along the power line paths (SVG `<animateMotion>` or a CSS `offset-path`);
  - `level = water / unit` lowers the water lens (max 20 marks), with an endless ripple on its surface;
  - the tree sways with CSS `rotate` around its base;
  - the calm world (no plan) shows slow ambient smoke, a few sparks and a full reserve.
- [ ] **Flip card and legend:** the flip card keeps both faces. The legend reads "1 puff = X g CO₂ · 1 spark = X Wh · 1 mark = X mL".
- [ ] **Verify:** build, then in the browser the motion loops, the flip shows more smoke and sparks and a lower reserve, and reduced motion stays static. Commit.

### Task 4: Node background
- [ ] Add `<Background variant="dots" gap={22} size={1.4} color="#c9c2b0" />` from `@xyflow/react`. Give `.flow` a paper-tone panel with rounded corners and a margin.
- [ ] Verify in the browser, then commit.

### Task 5: Review, browser check, PR update
- [ ] Get a fresh-reviewer pass and fix Critical/Important findings.
- [ ] Re-run `scripts/results_table.py` (the priority stays energy there, so check the README numbers don't change).
- [ ] Push, then update the PR #6 title and body.
