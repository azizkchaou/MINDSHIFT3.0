# MindShift 3.0 — shared context for AI assistants

This file is the single source of project context for every AI assistant on the team (Codex reads `AGENTS.md`; Claude Code reads it through `CLAUDE.md`; for ChatGPT paste `docs/CHATGPT_BRIEF.md`). Keep it up to date when decisions are made.

## The event
- **MindShift 3.0**: 24h Data Science & AI hackathon by GDSC ENET'Com, 5–6 Dec 2026, IIT Sfax.
- **Theme**: AI and environmental sustainability ("Vers une intelligence durable").
- Full brief (French): `Cahier_des_charges_MindShift3.0_GDSC_FR.pdf`.

## The challenge
Build an innovative solution that helps real users (developers, companies, students, decision-makers) **use LLMs more sustainably without sacrificing the quality they need**.

The solution must:
1. address a concrete problem about AI resource consumption (energy, carbon, water);
2. be built on the provided dataset `master_environmental_dataset.csv`;
3. show how it improves decisions or reduces estimated environmental impact **compared with a clearly defined baseline**.

Central message from the organizers: the goal is not the most powerful AI system, but using AI smarter and more responsibly. A well-defined problem, a credible solution and results you can explain and defend beat gratuitous technical complexity.

Any approach is allowed: ML, data science, LLMs, RAG, AI agents, mathematical optimization, simulation, decision visualization. No need to train a model from scratch.

Free choice of target(s), but the choice must be **justified**, with a **success metric** and a **baseline**. Possible targets: environmental impact (energy / carbon / water, with or without uncertainty), quality (intelligence index, code, reasoning, instruction following, long context, tool use), performance (time to first token, throughput), a composite indicator you define (efficiency, eco-design score), a decision (which model, for which task, under which constraint), a trajectory over time or at scale (trends, projections, scenarios).

## Deliverables and pre-selection checklist (all mandatory)
- [ ] Public GitHub repo accessible to the jury — https://github.com/azizkchaou/MINDSHIFT3.0
- [ ] README: project description + run / reproduce instructions
- [ ] Dependency list (e.g. `requirements.txt`) **and** a LICENSE file
- [ ] Working prototype that launches and runs
- [ ] Recorded demo video
- [ ] Presentation slides (problem, target users, approach, architecture, results)
- [ ] Solution is in scope (AI environmental footprint or impact/quality/performance trade-offs)
- [ ] Uses `master_environmental_dataset.csv`
- [ ] Declaration of any external data used

## Jury scoring (/100)
| Block | Criterion | Pts |
|---|---|---|
| Idea | Relevance & usefulness: real need, clear target user, concrete value | 15 |
| Idea | Innovation & originality: creative angle, real differentiation | 20 |
| Execution | Technical choices & stack justified, sensible trade-offs for 24h | 15 |
| Execution | Implementation & demo: end-to-end working flow, real results over static mockups | 25 |
| Pitch | Story: Problem → Solution → Tech → Demo, Q&A | 10 |
| Pitch | Slides: clean, readable, smooth hand-off to live demo | 5 |
| Pitch | Stage presence & energy | 10 |

## The dataset — `master_environmental_dataset.csv`
- 75 MB, **59,926 rows × 109 columns**. Not committed to git (see `.gitignore`); place it at the repo root.
- One row = **daily snapshot × model × output-length category**.
- 402 snapshot dates, 2025-09-10 → 2026-11-18. 82 model names, 62 API IDs, 8 companies (OpenAI 31 models, Meta 14, Anthropic 10, DeepSeek 9, xAI 7, Mistral 6, Google 4, Moonshot 1).
- `Query Length` = number of **generated output tokens** (300 / 1000 / 1500 / 2000), not prompt size.
- Model names include the reasoning-effort variant, e.g. `GPT-5 (minimal|low|medium|high)`, `Grok 3 mini Reasoning (high)`.

### Column families
| Family | # | Content |
|---|---|---|
| Identification | 10 | SnapshotDate, Model, API ID, Company, Size (Nano…Large, a category not a parameter count), Hardware, Host, ContextWindow, length, Query Length |
| Quality | 22 | Benchmarks: Artificial Analysis Intelligence Index, GPQA Diamond, HLE, MMLU-Pro, MMMU-Pro, CritPt, LiveCodeBench, SciCode, HumanEval, Terminal-Bench Hard, τ²-Bench Telecom, APEX-Agents, GDPval, AIME 24/25, Math 500, IFBench, AA-LCR, Omniscience (accuracy, non-hallucination, index), Chatbot Arena |
| Performance | 11 | First AnswerToken (s) (includes thinking time, up to 230 s+), first-chunk latency median + P5/25/75/95, tokens/s median + P5/25/75/95 |
| Infrastructure | 9 | GPU / non-GPU power draw (kW), max/min GPU utilization, non-GPU utilization, PUE, WUE site & source (L/kWh), CIF grid carbon intensity (kgCO2e/kWh). Constant per host. |
| Impact per request | 30 | `[Mean|Std] [Min|Max|Combined] [Energy (Wh) | Carbon (gCO2e) | Water (Site / Source / Site & Source, mL)]`. "Combined" = 50% Max + 50% Min scenario and is the main value; Std = uncertainty. |
| Projections | 9 | Energy (MWh), carbon (tCO2e), water (kL) for 1, 50, 100 billion prompts |
| Equivalences | 18 | Households, universities, gasoline cars, Atlantic flights, Olympic pools, people's annual drinking water × 3 scales |

### Infrastructure per host (constant)
| Host | Hardware | PUE | WUE site | WUE source | CIF |
|---|---|---|---|---|---|
| AWS | DGX H200/H100 | 1.14 | 0.18 | 3.142 / 5.12 | 0.3 / 0.385 |
| Anthropic | DGX H200/H100 | 1.14 | 0.18 | 3.142 / 5.12 | 0.3 / 0.385 |
| Azure | DGX A100, H200/H100 | 1.12 | 0.30 | 3.142 / 4.35 | 0.34 / 0.3528 |
| DeepSeek | DGX H800 | 1.27 | 1.20 | 6.016 | 0.60 |
| Google | TPU V6e | 1.09 | 0.30 | 1.10 | 0.231 |
| xAI | DGX H200/H100 | 1.50 | 0.36 | 3.142 | 0.385 |

### Data traps (read before writing any code)
- `SnapshotDate` is text `M/D/YYYY` → parse with `pd.to_datetime(..., format="%m/%d/%Y")`; string sorting is wrong.
- Most benchmark columns are **strings like `"84%"`**, with `"--"` for missing → strip `%`, coerce to float.
- `MedianTokens/s` and its percentiles are stored as text → `pd.to_numeric(errors="coerce")`.
- Read with `low_memory=False` (mixed dtypes). One column name contains `𝜏` — on Windows set UTF-8 output.
- **The Intelligence Index was rebased on 2026-01-07** (e.g. GPT-5 (high): 68 on 2026-01-06 → 44 on 2026-01-07). Never compare raw index values across that break; compare within a date, or use `aaii_pct` (percentile within the snapshot) from the loader.
- Length categories have uneven coverage: Long on all 402 dates, Medium 307, Short 221, **Extra Long only 2026-04-13 → 2026-07-07** (85 dates).
- Missing rates: Chatbot Arena ~99% (unusable), HumanEval / AIME 2024 / Math 500 ~89%, MMLU-Pro 78%, APEX-Agents 59%, Omniscience/GDPval ~35%, Intelligence Index 27%, core benchmarks (GPQA, LiveCodeBench, IFBench, HLE, SciCode, AIME 2025) ~13%, Terminal-Bench / AA-LCR / τ² ~3%.
- Model roster changes over time (50–68 models per snapshot; 67 on the first date, 55 on the last).
- All impact values are **modelled estimates** with uncertainty, not measurements — say so in the pitch.

### Early findings (latest snapshot 2026-11-18, Medium length)
- Energy per request spans **~250×**: Llama 3.1 8B 0.11 Wh → o3-pro 27.9 Wh.
- Reasoning effort is a big hidden cost: GPT-5 minimal 3.2 Wh (index 24) → low 5.0 (39) → medium 11.2 (42) → high 21.7 Wh (45). The last +3 points cost ~2× the energy.
- GPT-5 mini (medium) reaches index 39 at 2.9 Wh — same as GPT-5 (low) at 5.0 Wh.
- The same model on a different host can differ a lot: earlier snapshots show DeepSeek V3 at ~0.76 gCO2e on Azure vs ~6.4 gCO2e on DeepSeek's own host (~8×), water 7 mL vs 74 mL.
- Google (TPU V6e, CIF 0.231, low WUE) has much lower carbon and water per Wh than other hosts.
- Output length scales impact: median energy vs Short ≈ ×2.8 for Medium, ×4.3 for Long.
- Correlation between intelligence index and energy on one date ≈ 0.65 — quality costs energy, but with lots of efficient outliers.
- A model's energy per request varies over time (median coefficient of variation ≈ 18% across dates).

Re-run `python scripts/profile_dataset.py master_environmental_dataset.csv` to regenerate these numbers.

## Repo map
| Path | What |
|---|---|
| `src/mindshift/data.py` | **Always load data with `load_dataset()`**: it fixes every trap above. It adds `date`, `index_era` and `aaii_pct`, and has the `snapshot(df, date, length)` helper |
| `tests/` | `pytest` (CI runs it on the committed sample; the full-CSV test runs locally) |
| `data/sample_latest_snapshot.csv` | 165-row committed sample |
| `scripts/` | `profile_dataset.py` (stats), `make_sample.py` |
| `docs/WORKFLOW.md` | How the 2-person team works: branches, PRs, split, timeline |
| `docs/CHATGPT_BRIEF.md` | How to give this context to ChatGPT |
| `.claude/skills/jury-review/SKILL.md` | Scores work against the jury rubric. Claude: `/jury-review`. Codex/ChatGPT: follow that file's instructions |

Setup: `python -m venv .venv`, activate it, `pip install -r requirements.txt`, `pytest`.

## Status
- [x] Solution idea — **GreenFlow** (approved 2026-12-06). Design: `docs/superpowers/specs/2026-12-06-greenflow-design.md` (read its *Revision 1* too). Planner (model + Say Less prompt per step, editable workflow), agent team (Planner, Reviewer, Assistant) over a deterministic engine, living world, AI Wrapped. Principle: AI understands, code calculates; quality is a constraint, impact is minimized.
- [x] Stack — Python engine + agents behind FastAPI; React (Vite) interface with React Flow; LLM = Gemini API `gemini-3.5-flash-lite` (override with `GEMINI_MODEL`; key in `.env`). Its footprint is estimated from the dataset row "Gemini 2.5 Flash (Vertex)".
- [x] **Revision 2** (approved 2026-12-06): `docs/superpowers/specs/2026-12-06-greenflow-revision-2-design.md`. Quality first: every step's bar = best model's score on its benchmark − 3 points (`engine.QUALITY_MARGIN`), whatever the need level; the lightest model above the bar wins. Planner: 2–12 steps, only useful ones. No questions screen (the Planner reads stakes and length from the request). Interface: workflow left, world card right that flips to the baseline; Save-first switch re-picks via `/api/rebuild`; any model per step with its difference. Results (10 requests): 0 steps below the bar, −33% energy vs best single model (model choice alone), −44% with Say Less, −66% vs GPT-5 (high); GPT-5 mini is cheaper but reaches the bar on 0 steps.
- [x] **Revision 4** (approved 2026-12-06): `docs/superpowers/specs/2026-12-06-greenflow-revision-4-wrapped-agent.md`. AI Wrapped is agent-driven: the Labeller tags every conversation, then the **Analyst** (`src/mindshift/analyst.py`) investigates in a bounded tool loop (≤ 8 calls: top_conversations, read_conversation, relabel, pattern, finish). It cites numbers only through placeholders (`{r2.saved_pct}`) that code fills; a finding with a raw figure is dropped. It writes up to 3 findings and a "Next time" Say Less rewrite of a real prompt, priced by the engine. Failure → formula cards. ~30 s on the demo export.
- [x] **ReAct planning agent and chat Assistant** (merged 2026-12-06): `src/mindshift/react_agent.py` replaces the Planner + Reviewer pair with one Gemini function-calling loop. Tools are engine-only (`propose_steps`, `relabel_step`, `mark_as_function`, `remove_step`, `compare_models`, `evaluate_plan`, `finish`); every tool call carries a `reason` shown to the user as the agent's thought. **No AI steps**: the agent marks steps a plain tool does exactly (arithmetic, sorting, conversions) and gives the formula or code; they cost ≈ 0 (declared assumption) and the drawer offers "Use AI anyway". Caps: 6 turns, 16 tool calls; one-shot Planner as fallback. A normal run: 2–3 turns, ≈ 5 Wh of planning.
- Build time: ~6 h for 2 people; priorities in section 16 of the design.
- Demo chat history: `python scripts/make_demo_conversations.py` → `exports/demo/conversations.json` (real Claude export + 100 synthetic conversations, flagged `"synthetic": true`; `exports/` is git-ignored). Declare the synthetic data to the jury.
## API contract (Python ↔ React)
Types live in `src/mindshift/schemas.py` (StepLabels, ToolUse, PlannedStep, Impact, ModelChoice, StepResult, Baseline, AgentEvent). `StepResult.tool` (`{name, how}` or null): the step needs no AI, impact ≈ 0, and `choice` is the model to use if AI is used anyway. `AgentEvent.kind`: thought · action · observation (the planning agent's ReAct trace) or null. Label values: `task_type` code·math·long_documents·instructions·agent_tools·general; `output_length` short·medium·long; `need_level` basic·standard·high; `input_size` small·large; `priority` balanced·energy·carbon·water (default balanced: energy, CO2 and water each divided by the median at that length, summed).
- `POST /api/plan` `{who, task, priority}` → `{steps: StepResult[], totals: Impact, baselines: Baseline[3], planning_footprint: Impact, break_even_runs: number|null, agent_log: AgentEvent[]}`. Runs the ReAct planning agent (`react_agent.plan_with_agent`, ≤ 6 Gemini turns); if it fails, the one-shot Planner + Reviewer, and the failed attempt's cost is still counted. Invalid plan → 422 `{"detail": "Couldn't plan that — add a bit more detail"}`
- `POST /api/evaluate` `{steps: [{labels, model}], priority, scale}` (`model: null` = a No AI step, priced 0) → `{per_step: ModelChoice[], totals: Impact, baselines: Baseline[3]}` (multiplied by `scale`; no LLM call)
- `POST /api/rebuild` `{steps: [{title, why, say_less_prompt, labels, tool?}], priority}` → `{steps: StepResult[]}` (re-picks every step's model for a new priority; no LLM call)
- `GET /api/models?length=medium` → `[{model, host}]`
- `POST /api/wrapped` multipart `file`, `consent` → `{cards: {total, equivalents: {phone_charges}, most_expensive: {title, impact}, habits: string[], profile, saveable_pct|null, findings: [{headline, detail}], next_time: {title, original, say_less_prompt, model, saved_pct}|null}, actual: Impact, smart: Impact|null, labelling_footprint: Impact, agent_log: AgentEvent[], counts: {conversations, synthetic, estimated, skipped}}` (no consent → no agent, empty findings and log)
- `POST /api/wrapped/stream` same input → NDJSON lines: `{type: "event", agent, message}` as each step happens, then `{type: "result", data}` (the `/api/wrapped` body) or `{type: "error", detail}`. The app uses this one, to show the agents' steps live.
- `POST /api/assistant` `{message, steps: StepResult[], priority, conversation?: [{role, text}]}` → `{reply, priority, steps, totals, baselines, agent_log, cost: Impact}`. The chat assistant is a ReAct agent (`react_agent.chat_with_agent`, ≤ 4 Gemini turns) with engine tools: explain_step, compare_models, relabel_step, mark_as_function, use_ai, remove_step, set_priority, evaluate_plan, reply. If it fails, the one-shot Assistant answers.
Baselines are always in this order: "Best single model", "GPT-5 (high)", "GPT-5 mini (medium)".

## Conventions
- Python 3.10+. Keep the prototype runnable with one command and document it in the README.
- Don't commit the CSV. Don't invent data: any external data must be listed in the usage declaration.
