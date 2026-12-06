# GreenFlow: design

> Date: 2026-12-06 (hackathon day). Supersedes `docs/SOLUTION_OVERVIEW.md` where they differ (the Business feature and cost were dropped).
> Marked *(Claude's call)*: decisions Claude made that the team didn't explicitly take. Everything else was decided in the brainstorm.

## 1. Intent and the why
People use one big LLM, at maximum reasoning and with long answers, for everything. The provided dataset shows that this wastes a lot: energy per request varies ~250× between models; reasoning level multiplies it (GPT-5: 3.2 Wh minimal → 21.7 Wh high); answer length multiplies it again (~×4.3 Short → Long); 33 of the 43 models with an Intelligence Index score are beaten by another model that is at least as smart and uses less energy.

**GreenFlow** helps anyone (developer, teacher, student…) use AI with the smallest footprint **without ever lowering the quality they need**. It plans their AI work step by step (model + prompt per step), makes the impact *felt* through a living world, and shows them a mirror of their real past use (AI Wrapped).

The core principle: **satisfaction first**. Quality is a hard constraint; impact (energy, CO2, water) is what is minimized among the models that meet it. Savings come only from capacity nobody needed.

Architecture principle: **AI understands, code calculates**. LLM agents handle language and judgment; a deterministic Python engine over the dataset picks models and produces every number.

## 2. Goals
1. **Planner**: from a free-text request (who I am, what I want to do, what matters), produce an editable workflow of steps; each step has a recommended model + reasoning level and a "Say Less" prompt, with energy / CO2 / water and uncertainty.
2. **Agent team** (Planner, Reviewer, Assistant) visible through a "behind the scenes" panel.
3. **Living world**: an animated scene whose elements react to the current workflow's impact, compared against the baseline, with a scale control.
4. **AI Wrapped**: from a user's real ChatGPT or Claude export, animated cards about their real usage, and what they could have saved at the same quality.
5. Measured results against a defined baseline, for the README and slides.

## 3. Non-goals
- **Business / company workflow upload** (dropped).
- **Money cost** (no price data in the dataset; dropped).
- **Profile templates** for the split: the split always comes from the LLM (internet is always available).
- Wrapped does **not** lead to a follow-up action (no "now plan with GreenFlow" flow) for now.
- GreenFlow does **not** run the user's steps against the recommended models; it plans and advises.
- No user accounts, no database, no deployment requirement beyond running locally.

## 4. Anti-goals (failure even if it "works")
- Recommending a model below the quality the step needs. The engine must make this impossible.
- Any figure produced by an LLM instead of the engine.
- An LLM call on every edit (editing must be instant and AI-free).
- Comparing Intelligence Index values across the 2026-01-07 rebase.
- Presenting impact numbers as measurements: they are modelled estimates, always shown with uncertainty.
- Looking like "another dashboard of the CSV".
- Storing users' conversation exports.

## 5. Constraints
- 24h, 2 people (split: engine/agents vs interface; see `docs/WORKFLOW.md`).
- Must use `master_environmental_dataset.csv`, always through `src/mindshift/data.py` (`load_dataset()`, `snapshot()`), which fixes the data traps.
- LLM: **Gemini API, model `gemini-2.5-flash`** (the team has a key). It is in the dataset (Vertex, latest snapshot, Medium: 1.6 Wh, 0.37 gCO2e, 2.2 mL), so the agents' own footprint is computed from the dataset. Key in `.env` (git-ignored). Declared as external service in the README.
- Python 3.10+; one-command launch documented in the README.

## 6. Approaches considered
| | Approach | Trade-off |
|---|---|---|
| A | All Python, Streamlit | Fastest start, one language; but page reloads on each click kill smooth animation and editable nodes; looks like a dashboard |
| **B (chosen)** | **Python engine + agents behind an API, React interface** | Instant, animated, editable UI and defensible numbers; matches the 2-person split with the API as contract. Costs two languages and ~1h setup |
| C | All TypeScript (Next.js) | One language; but the engine leaves pandas and the existing loader/tests, weakening the data-science side |

The team picked **B with React**.

## 7. Architecture

```
React (Vite)                          Python (FastAPI)
┌───────────────────────┐   JSON    ┌──────────────────────────────────────┐
│ Request form          │──────────▶│ Agents (Gemini 2.5 Flash)            │
│ Workflow (React Flow) │◀──────────│   Planner · Reviewer · Assistant     │
│ Living world (SVG)    │           │        │ call tools                  │
│ Behind-the-scenes     │           │        ▼                             │
│ Wrapped cards         │           │ Engine (pandas, latest snapshot)     │
└───────────────────────┘           │   find_models · evaluate_workflow    │
                                    │   compare · explain                  │
                                    │ Export reader (ChatGPT / Claude)     │
                                    └──────────────────────────────────────┘
```

*(Claude's call)* Backend: FastAPI. Frontend: React + Vite, React Flow for the workflow, SVG + CSS/JS animation for the world.

## 8. The engine
**Data loaded at startup**: the latest snapshot (`snapshot(df)` per length category), i.e. roughly one row per model × length, with benchmark scores, impacts (Mean Combined Energy / Carbon / Water (Site & Source) and their Std), time to first token, context window, host.

**Step labels** (the contract between agents and engine; closed lists):

| Field | Values | Maps to |
|---|---|---|
| `task_type` | code · math · long_documents · instructions · agent_tools · general | Benchmark(s): code → LiveCodeBench, SciCode · math → AIME 2025 · long_documents → AA-LCR · instructions → IFBench · agent_tools → Terminal-Bench Hard, τ²-Bench Telecom · general → Intelligence Index |
| `output_length` | short · medium · long | Dataset length category (300 / 1,000 / 1,500 output tokens) |
| `need_level` | basic · standard · high | Quality threshold |
| `input_size` | small · large | Context-window filter |

**`find_models` algorithm** (filter, then sort):
1. Take rows of the step's length category.
2. Task score = the mapped benchmark (mean of the two when there are two, over those available). Drop models with no score for that task.
3. If `input_size = large`, drop models below a context-window minimum *(Claude's call: 128k tokens)*.
4. Quality threshold by `need_level` *(Claude's call)*: **high** = within 5 points of the best score for that task in the snapshot; **standard** = at or above the median; **basic** = at or above the 25th percentile.
5. Sort the survivors by the user's priority (energy by default; CO2 or water if the user says so); return the best plus up to 3 alternatives, each with score, impacts ± Std, time to first token, host.

**`evaluate_workflow(steps, scale)`**: sums impacts (and combines Std as the square root of the sum of squares *(Claude's call)*) for the plan and for the baseline, multiplied by the scale.

**`compare(step, model_a, model_b)`**: the quality and impact difference. **`explain(step)`**: the benchmark, threshold and dataset row behind the choice.

**Baseline (Planner)** *(Claude's call)*: every step done with **GPT-5 (high)**, the common "flagship at maximum reasoning" habit, at the length the user would get without Say Less (Long).

**Token interpolation** (for Wrapped and Say Less): impact for an arbitrary number of output tokens is interpolated linearly between the dataset's length rows for that model; beyond the largest available row, extrapolate with the last segment's slope.

## 9. The agent team
| Agent | Job | Tools | Never |
|---|---|---|---|
| Planner | Request → 2–6 labelled steps, each with a title, a short "why", and a **Say Less prompt** | none (pure structured output) | names a model or a number |
| Reviewer | Re-reads the request and checks each label; can raise or lower `need_level`, length, etc. | `find_models`, `compare` | goes below the user's stated need; more than 2 rounds |
| Assistant | Chat after the plan is shown: edits steps or priorities in plain words, explains choices | all four engine tools | crosses the quality threshold (the engine refuses) |

- Structured output: JSON validated against a schema (Pydantic); temperature 0; one retry on invalid output, then a clear message asking the user to add detail.
- A vague request is split straight away; the user fixes it in the workflow, and the Reviewer can flag unclear points.
- Every agent call's token usage is turned into a footprint through the engine (Gemini 2.5 Flash row) and shown in the world as "planning cost".
- **Behind the scenes panel**: a live log of agent messages and tool calls ("Reviewer: the quiz is for an exam, raising its quality… Engine: +0.4 Wh, +18 points").

## 10. Say Less
For each step, the Planner writes a ready-to-copy prompt that asks only for what's needed (e.g. "no explanations, no introduction"), and sets that step's `output_length`. The engine shows the saving: the same model at Long (what the user would usually get) vs the prompted length. Satisfaction first: steps that need length (e.g. "write the full course") keep it.

## 11. Planner screen and editing
- Request form: who you are, what you want to do, what matters.
- Workflow of nodes (React Flow). Each node: title, model + reasoning level, Say Less prompt with a copy button, Wh / gCO2e / mL.
- Clicking a node opens a panel: change model (from alternatives or any model), reasoning level, length; add/delete steps.
- **Editing calls the engine only** (`/evaluate`), never an LLM; the world updates instantly.
- *(Claude's call)* The user has the last word: they may pick any model, including one below the step's threshold. Such a node gets a visible "below your need" warning, and `/evaluate` returns a per-step `meets_need` flag. The "0 steps below threshold" metric applies to GreenFlow's recommendations, not to the user's manual overrides.
- The Assistant chat sits beside it.

## 12. The living world
| Element | Driven by |
|---|---|
| Tree (leaves, colour) | Carbon |
| Sea level | Water |
| City lights / battery | Energy |

- Plan vs baseline shown side by side.
- Scale control: one run → every week for a year → a class of 30 for a year *(Claude's call: these three presets plus a free multiplier)*. Uses the dataset's equivalences where they fit.
- Uncertainty shown as a band or range.
- Agents' own footprint shown as a small separate element.

## 13. AI Wrapped
- **Input**: the user's real ChatGPT or Claude data export, plus a period selector.
- **Reading**: for each assistant message, count output tokens from its text. Model: ChatGPT exports should record the model per message (**to verify on a real export**). Claude exports may not; then use the Claude model current at that date, marked "estimated".
- **Understanding**: with the user's explicit consent, short excerpts (the first lines of each conversation) go to the agents to label each conversation with the step labels. Nothing is stored.
- **Replay**: the engine computes the actual footprint and the smart one (right model + right length at the same quality).
- **"Same quality" (decided, option b)**: the smart model must meet the need level the agents detected for that conversation, the same rule as in the Planner. It is the quality the task needs, not the quality of the model the user happened to use.
- *(Claude's call)* **Coverage**: the actual footprint uses the snapshot of the conversation's date when the dataset covers it (2025-09-10 → 2026-11-18), otherwise the nearest covered date. The smart replay always uses the latest snapshot. Models not in the dataset are mapped to the closest model of the same family and version line, marked "estimated"; names that can't be mapped (e.g. "auto", unknown) are left out of the totals, and the cards say how many conversations were left out.
- *(Claude's call)* **No consent**: without consent, no excerpts are sent. Wrapped then shows only the cards that don't need labels (total footprint + equivalents, most expensive conversation, length habits), and says the "% you could save" card needs consent.
- **Cards**: total footprint + equivalents · most expensive conversation · habits (e.g. high reasoning on simple requests, long answers where short ones sufficed) · AI profile (a named persona) · % you could have saved, with the world showing actual vs smart.
- **Baseline**: the user's actual usage.

## 14. API contract (between the two teammates)
- `POST /plan` `{who, task, priorities}` → `{steps:[{title, labels, why, say_less_prompt, model, alternatives, impact}], baseline, totals, agent_log, planning_footprint}`
- `POST /evaluate` `{steps (with chosen models), scale}` → `{totals, baseline, per_step}`
- `POST /assistant` `{message, workflow}` → `{reply, workflow, agent_log}`
- `POST /wrapped` (multipart export file + period + consent flag) → `{cards, actual, smart}`
- `GET /models` → model list for the edit panel

The exact JSON fields are left to the builder, but must be agreed and written into `AGENTS.md` early so the interface can start on fake data.

## 15. Success metrics and results
| Feature | Baseline | Metric |
|---|---|---|
| Planner | Every step on GPT-5 (high) at Long length | % energy / CO2 / water saved, with **0 steps below their quality threshold** |
| Wrapped | The user's actual history | % saveable at equal quality |

*(Claude's call)* A fixed evaluation set of ~10 realistic requests across personas, run end to end, gives the README/slides results table (mean saving ± uncertainty). Optionally: the same steps chosen by an LLM reading the data instead of the engine, counting threshold violations, to justify "code calculates".

## 16. Build time and priorities (decided)
**About 6 hours of build for 2 people**, then ~1 hour for README, results table and video. The team aims for all features, in this priority order; anything not working at its cut point is dropped from the demo.

| Priority | What | Who |
|---|---|---|
| **Core, hours 0–4** | Engine on the dataset + tests · `/plan` and `/evaluate` · Planner agent with Say Less prompts | Python teammate |
| **Core, hours 0–4** | Request form · editable workflow (React Flow) · living world (tree, sea, lights) · plan vs baseline. Built on fake JSON first, then connected | React teammate |
| **2nd, if the core works at hour 4** | Reviewer agent + behind-the-scenes panel | Python |
| **3rd** | Light AI Wrapped: ChatGPT export only, 3 cards (total footprint + equivalents, most expensive conversation, % you could save) | Both |
| **Last** | Assistant chat; Claude exports; the remaining Wrapped cards | — |

The core alone must be a complete, demoable product. The team should request their ChatGPT exports at the start, since the email can take a while; without them, Wrapped is dropped.

## 17. Left to the builder
Exact JSON schemas, the prompt wording for each agent, component structure, visual style and animation details, the exact persona names in Wrapped, how the export is parsed in detail, test coverage.

## Revision 1 — after the hostile jury review and the originality check (2026-12-06)
A hostile-jury pass tested the engine logic on the latest snapshot; an originality search mapped existing tools. Claims below were checked against the data.

**Findings that change the design**
| # | Finding (checked) | Change |
|---|---|---|
| R1 | GPT-5 (high) is the 2nd most energy-hungry model (97 s to first token): an "everything on GPT-5 high" baseline looks like a strawman. A typical 3-step plan saves 96% against it, but 79% vs GPT-5 mini (medium) and 67% vs Gemini 2.5 Flash | Results table shows **3 baselines**: GPT-5 (high), GPT-5 mini (medium), and the **best single model that meets the workflow's highest need** (lead with this one) |
| R2 | On reasoning models, output length barely moves energy (GPT-5 high: 18.4 Wh Short, 21.7 Medium, 21.3 Long): thinking tokens dominate. Median Long/Short ≈ 2.9× across models. No data shows a terse prompt actually shortens answers | **Say Less** = two levers: **reasoning level** for reasoning models, **answer length** for the others. Its saving is shown as a separate line marked "if the prompt is followed". Interpolation is clamped so impact never decreases as tokens increase |
| R3 | One Gemini 2.5 Flash call ≈ 1.6 Wh; 3–4 agent calls ≈ 5–6 Wh, more than a cheap plan itself (~2.3 Wh) | Show the **break-even** next to the scale control: "planning pays for itself after N runs" |
| R4 | Thresholds are relative to the roster (includes legacy models like GPT-3.5, Llama 3 8B) and depend on the LLM's `need_level` label | Wording becomes "never below the threshold the engine is given". `explain` shows the benchmark and threshold. Legacy models excluded from the percentile pool *(Claude's call: models without an Intelligence Index score at the snapshot)*. Labels stay visible and editable |
| R5 | Data quirks: 1 duplicate model row at Short; some Medium models missing at Long; `ContextWindow` is text ("400k", "1m") | Engine drops duplicates (keep lowest-energy row per model+host), parses context window to tokens, falls back to the nearest length row when one is missing |
| R6 | Root-sum-of-squares assumes independent errors; they are not on a shared host | Combine Std by simple sum (conservative bound) |
| R7 | Benchmark coverage at Medium: Intelligence Index and AIME have 43/55 models; others 46–52 | Accepted; `general`/`math` steps just consider fewer models |

**Originality (for the pitch)**
- Closest prior art: LLM routers (OpenRouter, Not Diamond, RouteLLM) optimise **price per prompt** as a black box; footprint trackers (EcoLogits, AI Wattch) **measure after** the fact; ChatGPT Wrapped tools **count** chats. The selection rule "lowest footprint above a quality floor" is already published (research, ModelPilot eco mode): **don't claim to have invented it**.
- Real differentiators: (1) **AI Wrapped that prices your real history and computes what you could have saved** (no existing tool found) — the most original piece, lead the pitch with it; (2) **two levers per step** (model + reasoning/length), auditable row by row; (3) the step-wise workflow with "satisfaction first".
- Consequence: Wrapped moves to **2nd priority** (ahead of the Reviewer) **if a ChatGPT export is on disk by hour 2**; otherwise it stays 3rd.
