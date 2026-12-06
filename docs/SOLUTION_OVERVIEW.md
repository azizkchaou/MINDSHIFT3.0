# Solution overview (draft)

> Status: **draft from brainstorming, 2026-12-06.** This is the idea written as one whole, to read and react to. It is not final. Lines marked *(proposal)* were filled in by Claude and still need the team's OK.
>
> Working name: **GreenFlow** *(placeholder, rename freely)*.

---

## 1. The pitch in one sentence
Most people use one big AI model, at maximum reasoning, for everything. **GreenFlow plans your AI work step by step with the right model for each step.** It is never weaker than you need, and it shows you, through a living world, what each choice costs in energy, carbon and water.

## 2. The problem
- People choose an AI model by habit or brand. They can't see what a request really costs.
- Data from the provided dataset (latest snapshot, 2026-11-18, Medium length):
  - Energy per request varies **~250×** between models: 0.11 Wh to 27.9 Wh.
  - Reasoning level is a hidden cost. GPT-5 goes from 3.2 Wh (minimal) to 21.7 Wh (high). The last +3 points of intelligence cost about 2× the energy.
  - **33 of the 43 models with a score are "dominated"**: another model is at least as smart *and* uses less energy.
  - The same model on another host can emit **~8× more CO2** (DeepSeek V3: Azure vs DeepSeek's own host).
  - Output length multiplies impact: ×2.8 for Medium and ×4.3 for Long, compared with Short.
- So a large share of AI's footprint comes from **capacity nobody needed**, not from the useful work.

## 3. Who it is for
Everyone who uses AI, with one engine behind every case:

| User | Example need |
|---|---|
| Developer | Debug a race condition: needs strong reasoning on code |
| Teacher | Prepare a course from research papers: long reading, then simple writing |
| Student | Understand a lesson fast: clear explanation, quick answer |
| Startup CTO / company | Run thousands of AI calls per day: cost and impact at scale |

*(proposal)* In the pitch we show this through **3 personas** (teacher, developer, company), so the jury still sees a "clear target user".

## 4. The core principle: satisfaction first
- **Quality is a constraint, not a variable.** The recommended model must meet the real need of each step. We never suggest a weaker or lower-reasoning model when the task needs it.
- **Impact is what we minimize**, among the models that satisfy the need.
- The savings come only from **not paying for unneeded capacity**.

This also protects against the obvious objection ("just pick the smallest model").

## 5. The shared engine
All three features use one engine. It answers one question: **for this step, which model satisfies the need with the lowest footprint?**

**Input for one step**
- Task type: code, math, long reading, following instructions, agent/tools, general.
- Expected output length: Short / Medium / Long (300 / 1,000 / 1,500 output tokens in the data).
- Need level: from the profile and goal, e.g. "best accuracy, I can wait" vs "good enough, fast".
- Optional constraints: maximum wait time, preferred provider.

**Task type → which quality score matters** *(proposal)*

| Task type | Benchmark columns used |
|---|---|
| Code | LiveCodeBench, SciCode |
| Math | AIME 2025 |
| Following precise instructions | IFBench |
| Long documents | AA-LCR |
| Agents and tools | Terminal-Bench Hard, τ²-Bench |
| General | Intelligence Index |

**Need level → quality threshold** *(proposal)*
- High need: within a few points of the best model on that benchmark.
- Medium need: above the median model.
- Basic need: any model that covers the task.

**Output for one step**
- The model and reasoning level.
- Energy (Wh), carbon (gCO2e) and water (mL), **with uncertainty** (± from the `Std` columns).
- The quality score on the relevant benchmark, and the wait time (time to first token).
- A short "why this one" explanation.

The engine always uses **one snapshot date** (the latest by default). That avoids the Intelligence Index rebase trap.

## 6. Feature 1: Planner (before use)
**Goal: teach the user before they use AI.**

1. The user says who they are, what they want to do, and what matters to them.
2. The agent team (section 7) breaks the task into steps, and the engine picks a model for each one. The result is a **workflow of nodes**: each node says what you do at that step and which model to use.
3. The workflow is **editable**: change a node's model, reasoning level or length, and add or remove steps.
4. Every change updates the living world immediately.

```
 ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐
 │ 1 Find       │──▶│ 2 Read the   │──▶│ 3 Write the  │──▶│ 4 Make quiz  │
 │   sources    │   │   papers     │   │   course     │   │   questions  │
 │ small model  │   │ long-context │   │ mid model    │   │ small model  │
 │ short        │   │ model · long │   │ medium       │   │ short        │
 └──────────────┘   └──────────────┘   └──────────────┘   └──────────────┘
```

**Decided:** the task is always split by an LLM (no templates; internet is always available). If its reply is invalid, it retries once, then asks the user to add detail. **The world also shows the footprint of the agents' own calls.**

## 7. The agent team: AI understands, code calculates
The rule: **AI wherever judgment is needed, exact code wherever numbers are needed.** The agents never invent a model choice or a figure. They call the engine as a tool.

| Agent | Its job | It can | It can't |
|---|---|---|---|
| **Planner** (LLM) | Turn the user's request into labelled steps | Read the request, write steps | Choose models, give numbers |
| **Reviewer** (LLM) | Check that the plan really serves the user | Challenge labels, ask the engine "what if…", send corrections | Change the user's goal, make up numbers |
| **Assistant** (LLM) | Talk with the user once the plan is shown | Edit steps, change priorities, explain choices | Go below the quality threshold |
| **Engine** (Python, no AI) | Choose models, compute impacts | Filter and sort the dataset | Understand language |

**The Planner fills a fixed form.** Each step gets labels from closed lists only, so every label points to one exact part of the dataset:

| Field | Allowed values | Used by the engine for |
|---|---|---|
| `task_type` | code · math · long_documents · instructions · agent_tools · general | The benchmark column |
| `output_length` | short · medium · long | The dataset row (300 / 1,000 / 1,500 output tokens) |
| `need_level` | basic · standard · high | The minimum quality |
| `input_size` | small · large | The context-window filter |

The reply is JSON checked against a schema in Python, at temperature 0, so the same request gives the same split.

**The engine's tools**
- `find_models(task_type, length, need_level, input_size, priority)` → the best model plus alternatives, with scores and impacts.
- `evaluate_workflow(steps, scale)` → total energy, CO2 and water vs the baseline.
- `compare(step, model_a, model_b)` → the quality and impact difference between two choices.
- `explain(step)` → the numbers behind a choice: benchmark, threshold, dataset row.

**Example**

```
User: "Teacher. Course on climate change for final-year students,
       from 3 research papers, with a quiz. It's for their exam."

1. PLANNER  → ① Extract findings   long_documents · medium · high · large
              ② Write the course    general · long · standard
              ③ Create the quiz     instructions · short · basic
2. ENGINE   → a model per step + impacts
3. REVIEWER → "It's for an exam: wrong quiz answers hurt students.
               ③ should be 'standard'."
              compare(③) → +0.4 Wh, +18 points on IFBench → worth it
4. ENGINE   → recalculates ③
5. REVIEWER → "Plan OK." Stop.

Then the ASSISTANT:
User: "Water is scarce where I live, can you do better?"
      → find_models with water priority → step ② moves to a host that uses less water,
        same quality → the sea level goes down on screen.
```

**Rules that keep it reliable**
- The Reviewer gets 2 rounds at most.
- The quality threshold can't be crossed: the engine refuses.
- Every figure an agent writes must come from a tool result.
- The agents run on small models chosen by the engine itself, and their footprint is shown in the world. The system applies its own rule to itself.
- Editing a node by hand calls no LLM: the engine recalculates instantly.

**What the user sees:** a "behind the scenes" panel that shows the agents reasoning live ("Reviewer: the quiz is for an exam, raising its quality level… Engine: +0.4 Wh, +18 points"). This makes the AI visible: the agents reason, disagree and correct each other.

The Reviewer mostly raises quality when the context calls for it. That's proof the system doesn't just cut costs: it protects the user's satisfaction first.

## 8. The living world (shared by all features)
Numbers are hard to feel, so every choice is shown as a living scene:

| Element | Driven by |
|---|---|
| 🌳 A tree (leaves, colour) | Carbon (gCO2e) |
| 🌊 The sea level | Water (mL) |
| 💡 City lights / a battery | Energy (Wh) |
| 💰 A wallet *(optional)* | Cost: **not in the dataset**, would need public API prices, declared as external data |

- **Your plan vs the baseline**, side by side: the same workflow done with one top model at high reasoning everywhere.
- **Scale slider** *(proposal)*: one run → every week for a year → for a class of 30 → a company's volume. One run is only about 10 Wh, roughly one phone charge, so the world only reacts meaningfully at scale. The dataset's projections (1, 50, 100 billion prompts) and equivalents (households, cars, flights, Olympic pools) feed this.
- **Uncertainty is visible** (e.g. a shaded band), because all impact values are modelled estimates, not measurements.

## 9. Feature 2: AI Wrapped (after use)
**Goal: show users a mirror of their real usage.**

- **Input**: the user's ChatGPT or Claude data export, or a quick form ("how often, for what, with which model").
- **Period**: flexible: a month, a project, since you started. It doesn't have to be a year.
- **Privacy**: processed 100% locally. Nothing leaves the machine (the "Wi-Fi off" demo).
- **Animated cards**:
  - your total footprint and its real-world equivalents;
  - your most expensive conversation;
  - your habits ("you used high reasoning to fix typos");
  - your AI profile (e.g. "The Overkiller", "The Sprinter");
  - **the % you could have saved at the same quality.**
- **How "% saveable" works**: each past conversation is replayed through the engine. "This one used GPT-5 high; GPT-5 mini would have satisfied it."
- **Limit**: exact when the export names the model (ChatGPT). Estimated when it doesn't *(to verify for Claude and Gemini exports)*.

## 10. Feature 3: Business (at scale)
**Goal: change decisions where the volume is.**

- A company uploads its AI workflows. *(proposal)* Simple file format: one row per step, with columns `step, task_type, model_used, output_length, calls_per_month`.
- GreenFlow evaluates the current workflow with the same engine, then proposes an **optimized workflow** that keeps quality on every step.
- Output: monthly and yearly energy / CO2 / water (and cost if we add prices), current vs optimized, shown in the living world at company scale, plus an exportable report.
- B2C and B2B use **the same engine**. Only the input and the scale change.

## 11. How it answers the brief (section 2.3 of the cahier des charges)

| Target family | Our use |
|---|---|
| **Decision** (which model, for which task, under which constraint) | **Main target**: every node is this decision |
| **Quality** | **The constraint**: the per-step benchmark threshold |
| **Environmental impact** (with uncertainty) | **What we minimize**, shown in the living world with ± bands |
| Performance (time to first token) | Optional constraint ("I can't wait") |
| Trajectory / scale | The scale slider and Business volumes, using the dataset projections |

**Baselines and success metrics**

| Feature | Baseline | Success metric |
|---|---|---|
| Planner | The same workflow with one top model at high reasoning on every step | % energy / CO2 / water saved, **with 0 steps where quality drops** |
| Wrapped | **What the user actually did** (their real history) | % saveable at equal quality |
| Business | The company's current workflow | Absolute savings per month/year at equal quality |

## 12. Why it is original
- It isn't a leaderboard, a carbon calculator or a dashboard of the CSV.
- It decides **per step**, not once per user. Real work mixes easy and hard steps.
- It is **editable**, and every change shows its consequence instantly.
- It covers **before, after and at scale** with one engine: plan, reflect, scale.
- It makes the impact *felt* (the living world), not just read.

## 13. Demo story *(proposal, ~5 min)*
1. **Hook**: an AI Wrapped card. "Last month your AI use cost X; 70% of it bought you nothing."
2. **Problem**: three facts from the data (250× spread, dominated models, hidden reasoning cost).
3. **Planner, live**: the teacher persona types their task, and the workflow and the world appear.
4. **Edit live**: switch a step to the biggest model and watch the tree wilt and the sea rise. Then ask the Assistant "water is scarce here, do better" and watch the sea go down, with the agents' reasoning shown behind the scenes.
5. **Scale**: slide to "a class of 30 for a year", then the Business view for a company.
6. **Results**: savings vs baseline, with uncertainty, and quality kept on every step.

## 14. Data used
- **Provided**: `master_environmental_dataset.csv` (quality, performance, impact, projections, equivalents).
- **External, to declare**: an LLM API for the agents (Planner, Reviewer, Assistant); public API prices if we add cost.
- **User data**: chat exports, processed locally and never stored.

## 15. Scope for 24h *(proposal)*

| Priority | What |
|---|---|
| Must | The engine on real data · the Planner agent + editable nodes · the living world with plan vs baseline · the results table |
| Should | The Reviewer and Assistant agents with the "behind the scenes" panel · AI Wrapped with the quick form and a ChatGPT export · the scale slider |
| Could | Business upload · cost (prices) · Claude/Gemini exports |

## 16. Open questions
1. **Which feature is the hero of the demo** and gets built deepest?
2. **Vague requests**: should the Planner ask one clarifying question first, or always split right away?
3. **How "satisfied" is measured**: the exact quality thresholds per need level.
4. **Cost**: include it (external prices) or leave it out?
5. **The final name.**
