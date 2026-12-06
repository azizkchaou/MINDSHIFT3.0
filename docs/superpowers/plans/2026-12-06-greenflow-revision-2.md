# GreenFlow Revision 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Quality-first model choice (within 3 points of the best), no questions screen, up to 12 useful steps, a split-screen interface with a flippable world, and any model on any step.

**Architecture:** The engine changes one rule (the threshold). The Planner changes one limit and one sentence. A new endpoint, `/api/rebuild`, re-picks models when the priority changes. The interface (`app/`) drops the questions stage, splits into a workflow pane and a world card, and adds a model picker that prices any model through `/api/evaluate`.

**Tech Stack:** Python 3.10+, FastAPI, pandas, pytest; React (Vite), @xyflow/react.

**Spec:** `docs/superpowers/specs/2026-12-06-greenflow-revision-2-design.md`

## Global Constraints
- `QUALITY_MARGIN = 3.0` benchmark points below the best eligible model, for every need level and every task.
- `MAX_STEPS = 12` and `MIN_STEPS = 2`.
- The priority defaults to `energy`. Baselines stay in this order: "Best single model", "GPT-5 (high)", "GPT-5 mini (medium)".
- Every number in the interface comes from the engine. The interface never invents numbers.
- Never commit the CSV, `.env` or `exports/`. Work on a branch, then open a PR.

## Review Focus
1. **Large input with no model that fits:** the best score comes from models that fit. If none fit, the step falls back to the best scorer and is flagged as below the need, with no crash (existing test `test_no_qualifying_model_returns_best_scorer_flagged` keeps it).
2. **Changing the priority after the user picked a model by hand:** the hand-picked model stays and only the other steps are re-picked (Task 3, interface rule).
3. **A model with no score on that step's benchmark** in the picker: it shows "no score" and the step is flagged as below the bar, instead of NaN.
4. **The baseline "steps meeting the need" uses the new, stricter bar:** the count can drop, and the interface must show it, not hide it.
5. **A plan of 12 steps:** the layout stays readable. It wraps into rows instead of one 4,000-px line (Task 3 layout).

---

### Task 1: Engine — 3-point quality band

**Files:** Modify `src/mindshift/engine.py` (`HIGH_MARGIN`, `_rows_and_threshold`), `tests/test_engine.py`.

**Interfaces:** Produces `QUALITY_MARGIN: float = 3.0`. `_rows_and_threshold` keeps its signature `(labels, cat) -> (at_length, fits, threshold)`.

- [ ] **Step 1: Failing tests** in `tests/test_engine.py`:
  ```python
  @pytest.mark.parametrize("need", ["basic", "standard", "high"])
  def test_threshold_is_best_minus_margin_for_every_need(need):
      cat = load_catalog()
      labels = L("code", need=need)
      at_length, fits, threshold = _rows_and_threshold(labels, cat)
      best = fits.loc[~fits["legacy"], "score_code"].max()
      assert threshold == pytest.approx(best - QUALITY_MARGIN)

  def test_large_input_best_is_taken_among_models_that_fit():
      cat = load_catalog()
      _, fits, threshold = _rows_and_threshold(L("long_documents", need="standard", size="large"), cat)
      assert threshold == pytest.approx(fits.loc[~fits["legacy"], "score_long_documents"].max() - QUALITY_MARGIN)

  def test_pick_is_within_three_points_of_best():
      choice, alts = find_models(L("general", need="basic"))
      assert all(c.score >= c.threshold for c in [choice, *alts])
  ```
- [ ] **Step 2:** Run `pytest tests/test_engine.py -q`. Expected: FAIL (import error on `QUALITY_MARGIN` / median threshold).
- [ ] **Step 3: Implement.**
  - Replace `HIGH_MARGIN` with `QUALITY_MARGIN = 3.0`.
  - The pool is `fits` without legacy rows, falling back to `fits`, then to `at_length`.
  - `threshold = pool.max() - QUALITY_MARGIN`.
  - Update the module docstring and `explain()` wording to "within 3 points of the best".
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass. A `test_results` failure on `below_threshold == 0` is real; investigate it, don't loosen it.
- [ ] **Step 5:** Commit `feat(engine): pick within 3 points of the best model for every step`.

### Task 2: Planner — as many useful steps as needed (max 12) + `/api/rebuild`

**Files:** Modify `src/mindshift/agents.py` (`MAX_STEPS`, `PLANNER_PROMPT`), `src/mindshift/api.py`, `tests/test_agents.py`, `tests/test_api.py`, `AGENTS.md` (API contract).

**Interfaces:** Produces `POST /api/rebuild` `{steps: [{title, why, say_less_prompt, labels}], priority}` → `{steps: StepResult[]}`, built with `engine.build_step` (no LLM call).

- [ ] **Step 1: Failing tests:**
  - `test_plan_accepts_twelve_steps`: `GOOD["steps"] * 6` (12) is accepted.
  - The existing too-many test uses `GOOD["steps"] * 7` (14) and expects a rejection.
  - `test_planner_prompt_asks_for_useful_steps_only`: `"as many steps as the work genuinely needs"` is in `PLANNER_PROMPT`.
  - `test_rebuild_repicks_for_priority`: POST 2 planned steps with `priority="water"` returns 2 `StepResult`s whose `choice.model` equals `find_models(labels, "water")[0].model`.
- [ ] **Step 2:** Run `pytest tests/test_agents.py tests/test_api.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `MAX_STEPS = 12`.
  - Prompt line 1: `Split their request into steps: use as many steps as the work genuinely needs ({min} to {max}); never add a step that does not help.`
  - Add a line: `If the request says how serious or how long the work is, reflect it in need_level and output_length.`
  - Add the `RebuildRequest` model and the `/api/rebuild` endpoint.
  - Update the old line-39 assertion `<= 6` to `<= 12`.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass.
- [ ] **Step 5:** Document `/api/rebuild` in `AGENTS.md`. Commit `feat(planner): up to 12 useful steps; /api/rebuild re-picks for a priority`.

### Task 3: Interface — no questions, priority switch, split layout

**Files:** Modify `app/src/App.jsx`, `app/src/api.js`, `app/src/App.css`.

**Interfaces:**
- Consumes `/api/rebuild`.
- Produces these `api.js` exports:
  - `plan(request, priority)`;
  - `rebuild(steps, priority) -> Step[]`, built with the existing `step()` mapper, keeping ids and `after`.
- `QUESTIONS`, `clarify` and `priorityOf` are removed.

- [ ] **Step 1: Stages are `request → workflow`.**
  - The request form posts to `plan(request, priority)`.
  - The `priorities` free-text field stays as context in the task text.
  - The h1 under the form no longer promises questions.
- [ ] **Step 2: Priority switch** in the header: a segmented `Energy / CO₂ / Water` (`energy | carbon | water`), default `energy`.
  - **On change:** call `rebuild` for the steps without `overridden: true`, keep the overridden ones, then `evaluate` runs through the existing effect.
  - **Headline:** uses the priority's key (`energy_wh | co2_g | water_ml`) and its label.
  - **When the baseline doesn't meet every step:** the sentence reads "{baseline} meets the need on {n}/{N} steps".
- [ ] **Step 3: Layout.**
  - `.app` is a CSS grid: header row, then `minmax(0, 55fr) minmax(0, 45fr)`. `.flow` is on the left, a `.world-card` on the right holds `<World>`.
  - The landing stage keeps the full-width world below the form.
  - `layout()` wraps a column after 4 rows.
  - The drawer and log open over the left pane.
- [ ] **Step 4: Verify.**
  - `npm --prefix app run build` succeeds.
  - In the browser, with the backend on 8000: type a request and the plan appears without the questions screen. Switching to Water changes the headline unit and may change models.
- [ ] **Step 5:** Commit `feat(app): no questions screen, priority switch, split workflow/world layout`.

### Task 4: Interface — flippable world + any-model picker

**Files:** Modify `app/src/World.jsx`, `app/src/App.jsx`, `app/src/api.js`, `app/src/App.css`. Create `app/src/ModelPicker.jsx`.

**Interfaces:**
- `api.js` gains:
  - `models(length) -> [{model, host}]`, from `GET /api/models?length=`;
  - `tryModel(step, model) -> option`, from `/api/evaluate` with one step, scale 1, returning `per_step[0]` through `option()`.
- Each step keeps `recommended` (the engine's option at plan/rebuild time) and `overridden: boolean`.

- [ ] **Step 1: World flip.**
  - `World({ totals, baseline, steps })` keeps shared units.
  - The seam slider is replaced by a card with two faces:
    - **front:** `Landscape` of the plan, plus the "Your plan" readout;
    - **back:** `Landscape` of the baseline, plus its readout and a difference line per resource ("+X Wh vs your plan").
  - A "Flip to compare" button toggles `.flipped` (CSS `transform: rotateY(180deg)`, `backface-visibility: hidden`, 0.6 s).
  - It's keyboard reachable, and `prefers-reduced-motion` gets an instant swap.
- [ ] **Step 2: Model picker** in the drawer.
  - `ModelPicker` lists `models(lengthOf(step))` with a filter input.
  - **On pick:** call `tryModel`, then set the step's `model`, `company`, `score`, `threshold`, `meets_need` and `impact` from the result, with `overridden: true`.
  - **The drawer shows:**
    - the difference vs `recommended`: Δ energy, Δ CO₂, Δ water, Δ quality points ("no score" when null);
    - the warning "More than 3 points below the best model for this step" when `!meets_need`;
    - the button "Back to GreenFlow's pick", which restores `recommended` and sets `overridden: false`.
  - The existing 3 alternatives stay as quick picks through the same path.
- [ ] **Step 3: Verify.**
  - `npm --prefix app run build` succeeds.
  - In the browser: picking a heavy model shows a positive Δ, and the totals and world update. Picking a weak model shows the warning. Back restores the pick. The flip shows the baseline with its numbers.
- [ ] **Step 4:** Commit `feat(app): flip the world to compare; pick any model per step with its difference`.

### Task 5: Results and docs

**Files:** `README.md`, `AGENTS.md`, `docs/superpowers/specs/...revision-2-design.md` (results line).

- [ ] **Step 1:** Run `python scripts/results_table.py`, then paste the new table into the README and replace every old saving figure (50% / 67% / 95%) with the new means.
- [ ] **Step 2:** In `AGENTS.md`, update the Status section (Revision 2 approved, 3-point rule, max 12 steps, no questions screen) and the `/api/plan` notes.
- [ ] **Step 3:** Run `pytest -q`. Expected: all pass. Commit `docs: Revision 2 results and rules`.

### Task 6: Final review, live check, PR
- [ ] Get a fresh-reviewer pass on the branch diff and fix Critical/Important findings with tests.
- [ ] Run the full flow in the browser (plan → priority switch → model pick → flip).
- [ ] Push `aziz/revision-2` and open a PR to `main`.
