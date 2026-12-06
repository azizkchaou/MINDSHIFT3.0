# GreenFlow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build GreenFlow: from a plain-words request, an editable workflow with the lowest-footprint model that meets each step's need, a living world showing energy / CO2 / water vs baselines, and an AI Wrapped of a real chat history.

**Architecture:** A deterministic Python engine over the latest dataset snapshot picks models and computes every number. Gemini agents (Planner, Reviewer, Assistant) only produce labels and text, and call the engine as a tool. FastAPI exposes it; a React (Vite) app with React Flow and an SVG scene consumes it. FastAPI also serves the built React app, so one command runs everything.

**Tech Stack:** Python 3.10+, pandas, FastAPI, uvicorn, pydantic v2, google-genai (`gemini-2.5-flash`), python-dotenv; React 18 + Vite (JavaScript), `@xyflow/react`.

**Spec:** `docs/superpowers/specs/2026-12-06-greenflow-design.md` (including *Revision 1*, which overrides earlier sections).

## Global Constraints
- Always load data via `mindshift.data.load_dataset()` / `snapshot()`; never compare Intelligence Index values across dates.
- LLM model id exactly `gemini-2.5-flash`; key read from `GEMINI_API_KEY` in `.env` (git-ignored). Temperature 0, structured JSON output, one retry on invalid output.
- No LLM call in `/evaluate` or `/models`. Every figure shown comes from the engine.
- Impact columns: `Mean Combined Energy (Wh)`, `Mean Combined Carbon (gCO2e)`, `Mean Combined Water (Site & Source, mL)`; uncertainty from the matching `Std Combined …` columns, combined by **simple sum**.
- Impact must never decrease as output tokens increase (clamp interpolation).
- Synthetic conversations are flagged `"synthetic": true`; the UI shows a "includes demo data" badge when any are loaded. `exports/` is never committed.
- Wording: "never below the threshold the engine is given" (not "impossible").
- Python tests: `pytest -q` from the repo root must pass at every commit. CI has no CSV: tests that need it use the committed sample or skip.

## Review Focus
1. **A model present at one length but missing at another** → engine falls back to the nearest available length row instead of raising. Test in Task 2.
2. **A step whose need no model meets** (e.g. `long_documents` + `high` + `large`) → `find_models` returns the best-scoring model flagged `meets_need=False`, never an empty crash. Test in Task 2.
3. **Gemini returns invalid JSON or an unknown label twice** → `/plan` answers HTTP 422 with `"Couldn't plan that — add a bit more detail"`, not a 500. Test in Task 4.
4. **Export with unknown model names or no model field, or dates outside the dataset range** → counted as `estimated` / `skipped`, totals still computed. Test in Task 6.
5. **User edits a node to a model below the threshold** → `/evaluate` returns `meets_need=false` for that step and the node shows a warning; totals still update. Test in Task 4; UI in Task R2.

---

## Who does what (run in parallel from minute 0)

| Time | Person A (Python) | Person B (React) |
|---|---|---|
| 0:00–0:20 | Task 0 together: contract + setup | Task 0 together |
| 0:20–2:30 | Tasks 1, 2 (engine) | Task R1 (form + workflow on mock JSON) |
| 2:30–4:00 | Tasks 3, 4 (Planner agent + API) | Tasks R2, R3 (edit panel, living world) |
| **4:00 checkpoint** | **Connect: the core must run end to end** | |
| 4:00–5:00 | Task 6 (Wrapped backend) → Task 5 (Reviewer) | Task R4 (Wrapped cards, behind-the-scenes panel) |
| 5:00–6:00 | Task 8 (results table, README) → Task 7 (Assistant) only if all else works | Polish, then rehearse the demo |

Merge to `main` through small PRs at least every 90 minutes (`docs/WORKFLOW.md`).

---

### Task 0: Contract and setup (both, 20 min)

**Files:**
- Modify: `requirements.txt`, `AGENTS.md` (add an "API contract" section with the JSON below)
- Create: `.env.example`, `src/mindshift/schemas.py`

**Interfaces — Produces (the contract; both sides code against it):**

```python
# src/mindshift/schemas.py  (pydantic v2)
TaskType = Literal["code", "math", "long_documents", "instructions", "agent_tools", "general"]
Length   = Literal["short", "medium", "long"]
Need     = Literal["basic", "standard", "high"]
InputSize = Literal["small", "large"]
Priority = Literal["energy", "carbon", "water"]

class StepLabels(BaseModel): task_type: TaskType; output_length: Length; need_level: Need; input_size: InputSize
class PlannedStep(BaseModel): title: str; why: str; say_less_prompt: str; labels: StepLabels
class Plan(BaseModel): steps: list[PlannedStep]            # Planner output, 2–6 steps
class Impact(BaseModel): energy_wh: float; carbon_g: float; water_ml: float
                         energy_std: float; carbon_std: float; water_std: float
class ModelChoice(BaseModel): model: str; host: str; score: float | None; benchmark: str
                              threshold: float; meets_need: bool; ttft_s: float | None; impact: Impact
class StepResult(BaseModel): title: str; why: str; say_less_prompt: str; labels: StepLabels
                             choice: ModelChoice; alternatives: list[ModelChoice]
                             say_less_saving: Impact      # same model at "long" minus at its own length, floored at 0
class Baseline(BaseModel): name: str; impact: Impact
class AgentEvent(BaseModel): agent: Literal["planner", "reviewer", "assistant", "engine"]; message: str
```

HTTP contract (copy into `AGENTS.md`):
- `POST /api/plan` `{who, task, priority}` → `{steps: StepResult[], totals: Impact, baselines: Baseline[3], planning_footprint: Impact, break_even_runs: float|null, agent_log: AgentEvent[]}`
- `POST /api/evaluate` `{steps: [{labels, model}], priority, scale}` → `{per_step: ModelChoice[], totals: Impact, baselines: Baseline[3]}` (all multiplied by `scale`)
- `GET /api/models?length=medium` → `[{model, host}]`
- `POST /api/wrapped` multipart `file`, `consent` (bool) → see Task 6
- `POST /api/assistant` `{message, steps, priority}` → `{reply, steps: StepResult[], agent_log}`

- [ ] **Step 1:** Add to `requirements.txt`: `fastapi>=0.110`, `uvicorn[standard]>=0.29`, `pydantic>=2.6`, `google-genai>=1.0`, `python-dotenv>=1.0`, `python-multipart>=0.0.9`, `httpx>=0.27`. Run `pip install -r requirements.txt`.
- [ ] **Step 2:** Create `.env.example` with `GEMINI_API_KEY=`; each person copies it to `.env` and pastes the key.
- [ ] **Step 3:** Write `schemas.py` as above; add the contract section to `AGENTS.md`.
- [ ] **Step 4:** `pytest -q` → existing 4 tests pass. Commit `chore: API contract and dependencies`.

---

### Task 1: Model catalog (A)

**Files:** Create `src/mindshift/catalog.py`; Test `tests/test_catalog.py`

**Interfaces — Produces:**
- `TASK_BENCHMARKS: dict[str, list[str]]` = code → `["LiveCodeBench (Coding)", "SciCode (Coding)"]`; math → `["AIME 2025 (Competition Math)"]`; long_documents → `["AA-LCR (Long Context Reasoning)"]`; instructions → `["IFBench (Instruction Following)"]`; agent_tools → `["Terminal-Bench Hard (Agentic Coding & Terminal Use)", "𝜏²-Bench Telecom (Agentic Tool Use)"]`; general → `["Artificial Analysis Intelligence Index"]`
- `LENGTHS = {"short": "Short", "medium": "Medium", "long": "Long"}`
- `parse_context(value: str | float) -> int | None` — `"400k"`→400_000, `"1m"`→1_000_000, NaN→None
- `load_catalog(date: str | None = None) -> pd.DataFrame` — `functools.lru_cache`d. One row per (`Model`, `Host`, `length`) for that snapshot date (latest if None) across Short/Medium/Long; duplicates dropped keeping the lowest energy; adds `context_tokens` (int), `tokens` (= `Query Length`), `legacy` (bool: no Intelligence Index score), and one `score_<task_type>` column per task (mean of available benchmark columns, NaN if none).
- `row_for(cat, model: str, length: str) -> pd.Series` — that model's row at that length; if missing, the nearest available length (order short, medium, long); `KeyError` only if the model is absent entirely.

- [ ] **Step 1: Failing tests** (use the committed sample: `load_catalog` must accept `df=` injection — signature `load_catalog(date=None, df=None)`, cache only when `df is None`):
```python
def test_parse_context(): assert parse_context("400k") == 400_000; assert parse_context("1m") == 1_000_000; assert parse_context(float("nan")) is None
def test_catalog_one_row_per_model_host_length(sample_cat): assert not sample_cat.duplicated(["Model", "Host", "length"]).any()
def test_score_columns(sample_cat): assert {"score_code", "score_general"} <= set(sample_cat.columns)
def test_row_for_falls_back_to_nearest_length(sample_cat):  # drop one model's long row, ask for long
    ...; assert row_for(cat, m, "long")["length"] == "Medium"
```
(`sample_cat` fixture in `tests/conftest.py` = `load_catalog(df=load_dataset(SAMPLE_CSV))`; the sample is Medium-only, so the fallback test builds its own frame.)
- [ ] **Step 2:** `pytest tests/test_catalog.py -q` → FAIL (import error).
- [ ] **Step 3:** Implement `catalog.py`.
- [ ] **Step 4:** Tests pass. Commit `feat: model catalog from latest snapshot`.

---

### Task 2: Engine (A)

**Files:** Create `src/mindshift/engine.py`; Test `tests/test_engine.py`

**Interfaces — Consumes:** Task 1. **Produces:**
- `find_models(labels: StepLabels, priority: str = "energy", cat=None, k: int = 3) -> tuple[ModelChoice, list[ModelChoice]]`
- `impact_of(model: str, length: str, cat=None) -> Impact`
- `impact_for_tokens(model: str, tokens: int, cat=None) -> Impact`
- `evaluate_workflow(steps: list[tuple[StepLabels, str]], priority="energy", scale: float = 1, cat=None) -> dict` → `{"per_step": [ModelChoice], "totals": Impact, "baselines": [Baseline]}`
- `baselines(steps: list[StepLabels], cat=None) -> list[Baseline]`
- `explain(labels: StepLabels, model: str, cat=None) -> str` · `compare(labels, model_a, model_b, cat=None) -> dict` (score and impact deltas)
- `add(a: Impact, b: Impact) -> Impact`, `scale(i: Impact, f: float) -> Impact`

**Algorithm decisions** (from the spec + Revision 1):
1. Rows at the step's length; score = `score_<task_type>`; drop NaN scores; if `input_size == "large"` keep `context_tokens >= 128_000`.
2. Threshold pool = those rows with `legacy == False`. `high` → `max(pool) - 5`; `standard` → `median(pool)`; `basic` → 25th percentile of pool.
3. Qualifying = score ≥ threshold. Sort by the priority's Mean column ascending; return best + next `k`. If none qualifies, return the highest-scoring model with `meets_need=False`.
4. `impact_for_tokens`: points (`tokens`, impact) from the model's rows; linear interpolation; above the last point extend with the last segment's slope clamped to ≥ 0; then enforce non-decreasing (running max). Std interpolated the same way.
5. Baselines, all at `long` for every step: `"GPT-5 (high)"`, `"GPT-5 mini (medium)"`, and `"Best single model"` = the model whose score meets **every** step's threshold with the lowest total energy (if none meets all, the one meeting the most steps, ties by energy). Order in the list: Best single model first.

- [ ] **Step 1: Failing tests** (full CSV; `pytest.mark.skipif(not FULL_CSV.exists())`):
```python
def test_high_code_meets_threshold(): c, alts = find_models(StepLabels(task_type="code", output_length="medium", need_level="high", input_size="small")); assert c.meets_need and c.score >= c.threshold and len(alts) <= 3
def test_priority_changes_sort(): # water priority returns the lowest-water qualifying model
def test_impossible_need_flags_not_crash(): c, _ = find_models(StepLabels(task_type="long_documents", output_length="short", need_level="high", input_size="large")); assert isinstance(c.meets_need, bool)
def test_tokens_monotonic(): v = [impact_for_tokens("GPT-5 (high)", t).energy_wh for t in (100, 300, 700, 1000, 1500, 3000)]; assert v == sorted(v)
def test_evaluate_scales(): r1 = evaluate_workflow(steps, scale=1); r52 = evaluate_workflow(steps, scale=52); assert abs(r52["totals"].energy_wh - 52 * r1["totals"].energy_wh) < 1e-6
def test_baselines_names(): assert [b.name for b in baselines(labels)] == ["Best single model", "GPT-5 (high)", "GPT-5 mini (medium)"]
def test_std_is_sum(): # totals.energy_std == sum of per-step energy_std
```
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Pass. Commit `feat: deterministic engine`.
- [ ] **Step 5:** Run a 3-step teacher workflow by hand and paste the printed plan vs the three baselines into the PR description (first real result).

---

### Task 3: Planner agent + footprint (A)

**Files:** Create `src/mindshift/agents.py`; Test `tests/test_agents.py`

**Interfaces — Consumes:** `schemas.Plan`, `engine.impact_for_tokens`. **Produces:**
- `AGENT_MODEL = "gemini-2.5-flash"`; `AGENT_DATASET_MODEL = "Gemini 2.5 Flash (Vertex)"`
- `call_json(prompt: str, schema: type[BaseModel]) -> tuple[BaseModel, int]` — returns the parsed object and `usage_metadata.candidates_token_count`; `client.models.generate_content(model=AGENT_MODEL, contents=prompt, config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema, temperature=0))`; parse with `schema.model_validate_json(resp.text)`; one retry on `ValidationError`, then raise `PlanningError`.
- `plan_task(who: str, task: str, priority: str) -> tuple[Plan, Impact, list[AgentEvent]]` — Impact = footprint of the call(s) via `impact_for_tokens(AGENT_DATASET_MODEL, tokens)`.

Planner prompt must state: 2–6 steps; labels only from the allowed lists; `say_less_prompt` is a ready-to-send prompt asking only for what the step needs (for reasoning-heavy steps, say "think briefly"; for others, constrain format/length); steps that need length keep it; include 2 worked examples (developer debugging, teacher course).

- [ ] **Step 1: Failing tests** with `call_json` monkeypatched (no network in tests):
```python
def test_plan_task_returns_plan_and_footprint(monkeypatch): ...; plan, fp, log = plan_task("Teacher", "course from 3 papers", "energy"); assert 2 <= len(plan.steps) <= 6 and fp.energy_wh > 0 and log[0].agent == "planner"
def test_invalid_twice_raises(monkeypatch): # call returns bad JSON twice → PlanningError
```
- [ ] **Step 2–4:** fail → implement → pass. **Step 5:** one manual live call with the real key; print the plan. Commit `feat: planner agent on gemini-2.5-flash`.

---

### Task 4: API + one-command run (A)

**Files:** Create `src/mindshift/api.py`, `run.py`; Test `tests/test_api.py`

**Interfaces — Consumes:** Tasks 2, 3. **Produces:** the HTTP contract from Task 0, under `/api`; static files from `app/dist` mounted at `/` when that folder exists; CORS allowing `http://localhost:5173`.
- `/api/plan`: `plan_task` → for each step `find_models` + `say_less_saving` → totals, baselines, `break_even_runs = planning_footprint.energy_wh / (best_single_baseline.energy_wh - totals.energy_wh)` (None if the difference ≤ 0). `PlanningError` → HTTP 422 `{"detail": "Couldn't plan that — add a bit more detail"}`.
- `run.py`: if `app/dist` is missing, run `npm install` and `npm run build` in `app/`; then `uvicorn mindshift.api:app --port 8000` and open the browser.

- [ ] **Step 1: Failing tests** (`fastapi.testclient.TestClient`, agents monkeypatched):
```python
def test_plan_ok(client): r = client.post("/api/plan", json={...}); assert r.status_code == 200 and len(r.json()["baselines"]) == 3
def test_plan_invalid_422(client, monkeypatch): # plan_task raises PlanningError → 422 with the exact message
def test_evaluate_below_need_flag(client): # pick the lowest-scoring model for a high code step → per_step[0]["meets_need"] is False and totals present
def test_evaluate_calls_no_llm(client, monkeypatch): # make call_json raise; /api/evaluate still 200
```
- [ ] **Step 2–4:** fail → implement → pass. **Step 5:** `python run.py` (backend only for now) → `curl localhost:8000/api/models?length=medium` lists models. Commit `feat: FastAPI app and one-command launcher`.

---

### Task 5: Reviewer agent (A, after the 4:00 checkpoint)

**Files:** Modify `src/mindshift/agents.py`, `api.py`; Test `tests/test_agents.py`

**Produces:** `review_plan(who, task, plan: Plan, results: list[StepResult]) -> tuple[Plan, Impact, list[AgentEvent]]`. One `call_json` returning `{"changes": [{"step_index": int, "field": "need_level"|"output_length"|"task_type"|"input_size", "new_value": str, "reason": str}], "ok": bool}`; apply valid changes, re-run `find_models` for changed steps, log a `reviewer` event per change and an `engine` event with `compare()` deltas ("+0.4 Wh, +18 points on IFBench"). Max 2 rounds; stop when `ok`. `/api/plan` calls it after the Planner; its footprint adds to `planning_footprint`.

- [ ] **Test:** monkeypatched reviewer raising step 3 `need_level` basic→standard → that step's `labels.need_level == "standard"` and `agent_log` contains a `reviewer` event; a reviewer returning `ok: true` changes nothing; never more than 2 calls.
- [ ] fail → implement → pass → commit `feat: reviewer agent`.

---

### Task 6: AI Wrapped backend (A)

**Files:** Create `src/mindshift/wrapped.py`; Modify `api.py`; Test `tests/test_wrapped.py` (fixture: a tiny hand-written export in the test file, never the real one)

**Produces:**
- `parse_export(data: list[dict]) -> list[Conversation]` where `Conversation = {id, title, created_at (date), first_prompt (≤200 chars), synthetic: bool, replies: [{tokens, model, estimated}]}`; `tokens = ceil(len(text) / 4)`; `model` = message `"model"` if it is in the catalog, else `"Claude 4.5 Sonnet"` with `estimated=True`; non-Claude names not in the catalog → reply `skipped`.
- Actual footprint per reply: `impact_for_tokens(model, tokens, cat=load_catalog(date))` where date = the conversation date clamped into 2025-09-10…2026-11-18.
- With consent: one `call_json` labelling all conversations from `title` + `first_prompt` (batches of 50) → `StepLabels` each. Smart footprint per reply: `find_models(labels)` best model, `impact_for_tokens(best, min(tokens, LENGTH_TOKENS[labels.output_length]))` on the latest catalog, with `LENGTH_TOKENS = {"short": 300, "medium": 1000, "long": 1500}`.
- `POST /api/wrapped` → `{cards: {total: Impact, equivalents: {phone_charges: float}, most_expensive: {title, impact}, habits: [str], profile: str, saveable_pct: float|null}, actual: Impact, smart: Impact|null, counts: {conversations, synthetic, estimated, skipped}}`. Without consent: no LLM call, `smart` and `saveable_pct` null, `habits` only length-based.
- `phone_charges = energy_wh / 15` (assumption; declare in README). Habits: % of conversations labelled `basic` answered by an Opus model; % of replies longer than their label's `LENGTH_TOKENS`. Profile: "The Overkiller" if the first habit ≥ 30%, "The Novelist" if the second ≥ 40%, else "The Sober User".

- [ ] **Tests:** parsing counts human/assistant correctly; unknown model → `estimated`; date 2024-01-01 → clamped; no-consent path makes zero `call_json` calls and returns `saveable_pct is None`; `counts.synthetic` matches flagged conversations.
- [ ] fail → implement → pass → manual run on `exports/demo/conversations.json` → commit `feat: AI Wrapped backend`.

---

### Task 7: Assistant agent (A, only if everything else works)

**Files:** Modify `agents.py`, `api.py`. **Produces:** `assist(message, steps, priority) -> tuple[str, list[StepResult], list[AgentEvent]]`: one `call_json` returning `{"reply": str, "priority": Priority|null, "changes": [same shape as the Reviewer]}`; apply through the engine. Test with a monkeypatched "water matters most" → priority `water`, totals recomputed. Commit `feat: assistant chat`.

---

### Task 8: Results table + README (A, 5:00)

**Files:** Create `scripts/results_table.py`, `data/eval_requests.json` (10 requests across developer / teacher / student personas); Modify `README.md`.
- [ ] `python scripts/results_table.py` runs `/plan` logic on the 10 requests and prints a Markdown table: per request, plan energy/CO2/water ± std, saving % vs each of the 3 baselines, steps below threshold (must be 0), planning footprint, break-even runs; plus the mean row.
- [ ] Paste the table into the README results section; fill run instructions (`copy .env.example .env`, `pip install -r requirements.txt`, `python run.py`), the external-data declaration (Gemini API; phone-charge 15 Wh assumption; synthetic demo conversations), and the honesty notes (modelled estimates; Say Less saving "if the prompt is followed"). Commit `docs: results and README`.

---

### Task R1: React app, form and workflow on mock data (B)

**Files:** Create `app/` (`npm create vite@latest app -- --template react`), `app/src/api.js`, `app/src/mock/plan.json`, `app/src/mock/evaluate.json`, `app/src/components/RequestForm.jsx`, `app/src/components/Workflow.jsx`, `app/src/components/StepNode.jsx`; `app/vite.config.js` proxies `/api` → `http://localhost:8000`.

**Interfaces — Produces:** `api.js` exports `plan(body)`, `evaluate(body)`, `models(length)`, `wrapped(formData)`, `assistant(body)`; each returns the mock JSON when `import.meta.env.VITE_MOCK === "1"`, else `fetch("/api/...")`.
- [ ] Write `mock/plan.json` by hand exactly in the Task 0 contract shape (3 teacher steps).
- [ ] Form (who / task / priority select energy·carbon·water) → `plan()` → React Flow (`@xyflow/react`) renders steps left-to-right; each `StepNode` shows title, model, Wh · gCO2e · mL, the Say Less prompt with a Copy button, and a red "below your need" badge when `meets_need` is false.
- [ ] Check: `VITE_MOCK=1 npm run dev` shows the 3 nodes. Commit `feat(app): form and workflow`.

### Task R2: Edit panel (B)
- [ ] Clicking a node opens a side panel: model select (alternatives first, then all from `models(length)`), length select, need select, delete step, "+ add step". Every change calls `evaluate()` (debounced 150 ms) and updates nodes and totals. No call to `/api/plan` here.
- [ ] Check with mock, then with the real API at the 4:00 checkpoint. Commit `feat(app): edit panel`.

### Task R3: Living world (B)
**Files:** `app/src/components/World.jsx`
- [ ] SVG scene, two side-by-side panels: "Your plan" and the selected baseline (dropdown of the 3 baselines, default "Best single model"). Tree leaf density and colour ← carbon; sea height ← water; lit windows ← energy. Each maps value / max(plan, baseline) to 0–1; CSS transitions 600 ms. Uncertainty shown as a faint band around the sea line (± std).
- [ ] Scale control: presets "Once" (1), "Every week for a year" (52), "A class of 30 for a year" (1560) + free number; passes `scale` to `evaluate()`.
- [ ] Small "Planning cost: X Wh — pays for itself after N runs" line from `planning_footprint` / `break_even_runs`.
- [ ] Commit `feat(app): living world`.

### Task R4: Behind-the-scenes panel + Wrapped cards (B)
- [ ] Collapsible panel listing `agent_log` events with the agent's name and colour.
- [ ] Wrapped page: file input + consent checkbox ("send the first lines of each conversation to Gemini to classify them") → `wrapped()` → 5 animated cards (total + phone charges, most expensive conversation, habits, profile, % saveable) and the world in "actual vs smart" mode. Show the "includes demo data" badge when `counts.synthetic > 0`, and the estimated/skipped counts.
- [ ] Commit `feat(app): wrapped and agent panel`.

---

## Definition of done (hour 6)
- `python run.py` on a fresh clone (with `.env` and the CSV) opens the app; the teacher request produces a workflow, edits update the world instantly, `pytest -q` passes.
- README has the results table with 0 steps below threshold, run instructions and the external-data declaration.
