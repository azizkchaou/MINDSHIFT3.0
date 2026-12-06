# GreenFlow — Eco-Design for AI Workflows

> **Same intelligence. A fraction of the footprint.**
>
> MindShift 3.0 — GDSC ENET'Com · Data Science & AI Hackathon · December 5–6, 2026 · IIT Sfax
> *(GreenFlow is a working name.)*

---

## 1. One-line pitch

GreenFlow lets companies **import** their existing AI workflows, and individuals **describe** theirs in plain words. It then shows the real energy, carbon and water footprint of every node, **optimises** the whole workflow under quality and speed constraints, and makes the impact visible through a tree whose leaves are real, traceable quantities from the dataset.

---

## 2. The problem

- AI is no longer one question to one model. Companies and creators chain **several LLM calls** in automations and agents (n8n, Zapier, LangChain, custom code).
- Every node runs a model chosen **once, by default**, often the most powerful one, with reasoning on "high" and long answers. **Nobody sees what it costs.**
- Models are far from equal: the most energy-intensive use **over 70× more energy** than the most efficient ones for a long prompt (Jegham et al., 2025).
- **Jevons paradox:** as AI gets cheaper per query, total usage, and therefore total impact, keeps growing. Better models are not enough; we also need **better usage**.

---

## 3. Our key insight: the "reasoning tax"

Computed from `master_environmental_dataset.csv` (average of the last 30 days, up to 18 Nov 2026):

> **GPT-5 in "high" reasoning mode uses 18.9 Wh to answer a single word** (a 3-class urgency label).
> It "thinks" for ~88 s before answering. The energy goes into **hidden thinking time**, not into the answer.

The same task with **GPT-5 mini (medium)** and a 50-token limit uses **2.3 Wh (−88%)**, with nearly the same instruction-following quality (IFBench 73 → 71).

**Most waste in AI workflows comes from oversized models and unnecessary reasoning, and it is invisible.** GreenFlow detects it automatically.

---

## 4. The solution: one platform, two entry points

Both entry points use **the same footprint engine, the same canvas and the same optimiser**.

### 4.1 B2B: optimise the company's existing workflows

1. **Import** one or several workflows (n8n JSON export; the OpenAI / Anthropic / Gemini nodes contain the model ID).
2. GreenFlow **draws each workflow** on the canvas and computes the footprint of every node.
3. **Company summary:** total footprint of all workflows per day and per year, ranking of the most polluting workflows and nodes.
4. **Optimise** → before/after for each workflow → **export the optimised workflow back as n8n JSON**, ready to re-import.

### 4.2 B2C: describe it, we build it

For students, freelancers and small creators who automate tasks.

1. The user **describes what they want in plain words**, e.g. *"Summarise a long text, then translate it and write a short email."*
2. An LLM (Gemini, free tier) **builds the workflow** node by node. If generation fails, **ready-made templates** are available.
3. The user **edits it freely**: change a node's model (GPT ↔ Claude ↔ Gemini ↔ Llama…), reasoning level, answer length, repetitions; add or remove nodes.
4. **Optimise** → before/after.

### 4.3 What every node contains

| Setting | Example |
|---|---|
| Name | "Summarise the email" |
| Task type | summary, classification, code, maths, writing, translation, long document… (decides which benchmark measures quality) |
| Model | any of the 82 models in the dataset |
| Reasoning level | high / medium / low / minimal (when the model has it) |
| Answer length | short / medium / long, or a number of tokens |
| Repetitions | how many times the node runs per execution (e.g. agent loops) |
| 🔒 Lock | "keep this model": the optimiser will not change it |

**Global settings:** executions per day, maximum total latency, minimum quality.

---

## 5. The visuals: every element is a real quantity

Not decoration. **Every visual element is a fixed, real unit computed from the dataset**, with a visible legend and a hover that traces it back to its source node.

| Criterion | Visual | Real unit |
|---|---|---|
| **CO₂** | 🌳 **A tree that loses leaves** | 🍂 1 leaf = 1 g CO₂ (per-run view) or 1 kg (per-year view) |
| **Water** | 🥛 **A glass filling up** | 💧 1 drop = 10 mL |
| **Latency** | ⏳ **An hourglass / waiting bar** | the real seconds the end user waits |
| **Quality** | ⭐ **Stars / gauge** | score on the node's task benchmark |

- **Hovering a leaf:** *"This leaf comes from node 2 (o3): 2.06 g CO₂ per call. Source: dataset, 30-day average."*
- **On "Optimise":** leaves grow back, the glass empties, the hourglass speeds up, and the stars stay lit.
- **The unit adapts to the scale** (per run / per day / per year), so the tree never needs millions of leaves.
- **Yearly view (B2B):** *"Your workflows need **N trees** working all year to absorb their CO₂"*, plus counters from the dataset's equivalent columns (cars, transatlantic flights, Olympic swimming pools, households) and *"= N Google searches"* (0.30 Wh per search, from the paper).
- **Exact numbers are always shown next to the visuals.** The visual carries the emotion, the numbers carry the credibility.

---

## 6. How it works

### 6.1 The footprint engine

For each model, the dataset gives the impact per query at **4 output lengths** (300, 1,000, 1,500, 2,000 tokens), every day for 402 days.

1. **Recent average:** use the **last 30 days** of snapshots, not one day, to smooth daily speed variations. (For the same model, energy per short query ranges from 5.6 to 28.3 Wh across the period.)
2. **Any answer length:** fit a line `E(n) = a + b·n` per model across the 4 lengths. Energy is almost linear in output tokens, following the paper's formula. Same for CO₂ and water.
3. **Uncertainty:** use the `Std` columns to show a **range**, e.g. *"between 2.4 and 3.4 g CO₂"*.
4. **Latency per node:** `time to first token + tokens ÷ tokens per second`.

The paper's formulas behind the dataset:

```
E (kWh)   = ((output tokens / TPS) + latency) / 3600 × (P_GPU × U_GPU + P_nonGPU × U_nonGPU) × PUE
Water (L) = (E / PUE) × WUE_site + E × WUE_source
CO₂ (kg)  = E × CIF
```

The dataset's `Combined` columns are **50% Max scenario + 50% Min scenario** (high and low GPU-utilisation assumptions).

### 6.2 Mapping task → quality benchmark

| Node task | Benchmark used |
|---|---|
| Code | LiveCodeBench, SciCode |
| Maths | AIME 2025 |
| Science / reasoning | GPQA Diamond |
| Writing, formatting, classification | IFBench (instruction following) |
| Summary of long documents | AA-LCR (long context) |
| Factual answers | AA-Omniscience (non-hallucination rate) |
| Agents, tools | Terminal-Bench Hard, τ²-Bench |
| Fallback | Artificial Analysis Intelligence Index |

Avoid HumanEval, Math 500, AIME 2024 and MMLU-Pro: they are filled in only ~10–22% of rows.

### 6.3 The optimiser (MILP, solved with PuLP)

**Variables:** `x[n, m] ∈ {0,1}` = 1 if node `n` uses model `m` (a model at a given reasoning level).

**Constraints:**
1. One model per node: `Σ_m x[n,m] = 1`
2. Quality per node: `Σ_m score[m, task_n] · x[n,m] ≥ Q_min[n]`
3. Total latency (longest path of the workflow): `≤ L_max`
4. Locked nodes keep their model: `x[n, m_locked] = 1`
5. Context window large enough for the node's input

**Objective:** minimise the weighted, normalised impact

```
min Σ_n Σ_m ( w_CO2 · CO₂[m,n] + w_water · water[m,n] + w_energy · energy[m,n] + w_latency · latency[m,n] ) · x[n,m]
```

The optimiser also **shortens answer lengths** where the task allows (a classification needs 50 tokens, not 300) and **lowers reasoning levels** where they are not needed.

**Why a solver instead of a simple sort:** constraints like *total* latency link the nodes together. Choosing a slow model for node 1 forces a faster one for node 3, so nodes cannot be decided one at a time.

---

## 7. Baseline and success metric (required by the brief)

- **Baseline:** the workflow as it is (B2B: the imported workflow; B2C: default choices, i.e. a flagship model with high reasoning and long answers).
- **Result:** the optimised workflow.
- **Success metric:** **% of CO₂, water and energy saved per execution, at equal quality** (quality difference shown per node), plus the change in total latency.

### Worked example (real numbers from the dataset)

A customer-support workflow, 20,000 tickets per day, 3 nodes:

| Node | Before | After |
|---|---|---|
| 1. Classify urgency | GPT-5 (high), 300 tokens | GPT-5 mini (medium), 50 tokens |
| 2. Summarise customer history | o3, 2,000 tokens | GPT-5 mini (medium), 400 tokens |
| 3. Draft the reply | Claude 4.1 Opus, 1,500 tokens | Claude 4.5 Sonnet, 400 tokens |

| Per ticket | Before | After | Change |
|---|---|---|---|
| Energy | 37.1 Wh | 8.9 Wh | **−76%** |
| CO₂ | 12.1 g | 2.9 g | **−76%** |
| Water | 180 mL | 44 mL | **−76%** |
| Total latency | 171 s | 52 s | **−70% (3× faster)** |
| Quality (avg. IFBench) | 66.3 | 66.3 | **equal** |

**Per year:** ~206 MWh saved · ~68 t CO₂ avoided (≈ 15 cars driven for a year, at ~4.6 t CO₂ per car per year) · ~990 m³ of water saved.

*Assumption: each answer uses its full token limit (worst case).*

---

## 8. How we use the dataset

| What GreenFlow does | Columns used |
|---|---|
| Recognise the model in a workflow | `API ID`, `Model`, `Company` |
| Recent average, trends | `SnapshotDate` (402 snapshots) |
| Footprint for any answer length | `length`, `Query Length`, `Mean Combined Energy (Wh)`, `Mean Combined Carbon (gCO2e)`, `Mean Combined Water (Site & Source, mL)` |
| Uncertainty ranges | `Std Combined …` columns, `Min` / `Max` scenarios |
| Quality per task | `IFBench`, `LiveCodeBench`, `SciCode`, `AIME 2025`, `GPQA Diamond`, `AA-LCR`, `AA-Omniscience…`, `Terminal-Bench Hard`, `τ²-Bench`, `Artificial Analysis Intelligence Index` |
| Latency | `MedianFirst Chunk (s)`, `MedianTokens/s` (+ percentiles) |
| Reasoning levels | model variants in `Model` (high / medium / low / minimal) |
| Explain why a node pollutes | `Hardware`, `Host`, `PUE`, `WUE (Site)`, `WUE (Source)`, `CIF` |
| Yearly / at-scale view | projections for 1 / 50 / 100 billion prompts |
| Real-world equivalents | car, flight, household, university, swimming pool, drinking-water equivalent columns |

### Data cleaning notes
- Benchmark scores are stored as text (`"76%"`) → convert to numbers.
- The Intelligence Index is missing in ~27% of rows; `Chatbot Arena` is empty.
- The Intelligence Index was rescaled over time (e.g. GPT-5 high: 67 → 45): **never compare scores across distant dates**; use the recent window.

---

## 9. Architecture

```
            master_environmental_dataset.csv
                          │
          Data preparation (Python, pandas)
          → models.json : per model, 30-day averages,
            footprint line E(n) = a + b·n (energy, CO₂, water) ± std,
            latency, benchmark scores
                          │
              Backend API (FastAPI + PuLP)
   /models · /footprint · /optimize · /generate · /import/n8n
                          │
            Frontend (React + Vite + React Flow)
   Canvas · node settings · totals · before/after
   Tree / glass / hourglass / stars (Framer Motion)
```

**Stack:** Python, FastAPI, pandas, PuLP (free CBC solver, reproducible by the jury), React, Vite, React Flow, Framer Motion, Gemini API (free tier) for text → workflow.

---

## 10. Scope

### ✅ In scope (8 hours, 2 people)
1. Footprint engine (`models.json`)
2. Canvas with nodes, settings and totals
3. Optimise (PuLP) + before/after
4. Tree 🌳 + glass 🥛 + hourglass ⏳ with real units and hover
5. B2C: plain words → workflow (Gemini) + 3 templates as fallback
6. B2B: n8n JSON import (one or several) + company summary

### 🔮 Future work (mention in the pitch)
- Live execution of original vs optimised workflows to prove equal quality (e.g. Gemini Pro vs Flash)
- Eco-copilot: hybrid RAG (text-to-pandas on the dataset + RAG on the paper) to answer *"why is this node polluting?"*
- **Semantic cache node:** "the greenest call is the one you don't make"
- Pareto slider (quality ↔ environment ↔ speed)
- Zapier, LangChain and code import; a GitHub Action that flags footprint increases in pull requests
- Alerts when a greener model reaches the same quality (using the daily snapshots)
- User accounts and saved workflows

---

## 11. Eight-hour plan

| Time | Person A — data / backend | Person B — frontend |
|---|---|---|
| 0:00–0:30 | Repo setup, clean dataset → `models.json` | Vite + React Flow setup, layout |
| 0:30–3:00 | API: `/models`, `/footprint`, `/optimize`, n8n parser | Canvas: nodes, settings panel, totals |
| 3:00–4:30 | `/generate` (Gemini) + templates | Connect API, before/after view |
| 4:30–6:00 | B2B multi-workflow summary, tests | Tree, glass, hourglass |
| **6:00** | **🧊 Feature freeze** | |
| 6:00–7:00 | README, licence, `requirements.txt`, dataset section, data disclosure | Record the demo video |
| 7:00–8:00 | Slides + rehearse the pitch twice | |

**Rules:** commit and push every hour · record a demo video as soon as something works (~4:30) · anything blocked for more than 20 minutes gets dropped.

---

## 12. The pitch (≈ 3 minutes)

1. **Problem:** *"Companies and creators automate with AI. Each workflow chains several models, chosen once, by default. Nobody sees what it costs."*
2. **Evidence:** the Jegham et al. paper (co-authored at the University of Tunis): over 70× difference between models.
3. **Discovery:** *"GPT-5 in high mode uses 18.9 Wh to answer one word."* The reasoning tax.
4. **Demo:**
   - B2C: type a task in plain words → the workflow builds itself → the tree loses its leaves.
   - Click **Optimise** → leaves grow back → **−76% CO₂, same quality, 3× faster**.
   - B2B: import a company's n8n workflows → savings in tonnes of CO₂ per year → export the optimised version.
5. **Close:** *"We don't ask you to stop using AI. We help you use it better. Same intelligence, a fraction of the footprint."*

### Judging criteria coverage

| Criterion | Points | How GreenFlow scores |
|---|---|---|
| Relevance & usefulness | 15 | Real users (companies, creators), real workflows, real decision |
| Innovation & originality | 20 | Workflow-level footprint, reasoning-tax insight, traceable visuals, n8n round-trip |
| Technical choices | 15 | MILP optimisation, paper's formulas, uncertainty, clean architecture |
| Implementation & demo | 25 | End-to-end flow: describe/import → measure → optimise → export |
| Storytelling, slides, presence | 25 | Problem → discovery → live demo → impact |

---

## 13. Limitations (say them openly)

- Figures are **estimates**, not measurements: hardware is inferred, and PUE, WUE and CIF are regional or national averages.
- The paper assumes a **batch size of 8**; with smaller batches, energy per query would be ~45% higher.
- **Scope 3** (GPU manufacturing) is excluded, so the figures are a **lower bound**.
- The dataset counts **output tokens only**, not the prompt.
- Benchmarks measure hard tasks, not each user's exact task: GreenFlow **suggests**, the user **confirms**.
- Token limits are treated as actual answer lengths (worst case).

---

## 14. Deliverables checklist (pre-selection)

- [ ] Public GitHub repository, accessible via its link
- [ ] README: project, how to run and reproduce
- [ ] `requirements.txt` (and `package.json`) + LICENSE file
- [ ] Working prototype
- [ ] Recorded demo video
- [ ] Presentation slides
- [ ] Fits the challenge (AI footprint and trade-offs) ✅
- [ ] Uses `master_environmental_dataset.csv` ✅
- [ ] **Data disclosure:** external data used, e.g. CO₂ absorbed per tree per year, CO₂ per car per year, energy per Google search (from the paper)

---

## 15. References

- Jegham, N., Abdelatti, M., Elmoubarki, L., Hendawi, A. — *How Hungry is AI? Benchmarking Energy, Water, and Carbon Footprint of LLM Inference*, arXiv:2505.09598 (2025). https://arxiv.org/abs/2505.09598
- GreenServ — context-aware dynamic routing for multi-model LLM inference, arXiv:2601.17551. https://arxiv.org/html/2601.17551
- GAR — carbon-aware routing for LLM inference via constrained optimisation, arXiv:2605.11603. https://arxiv.org/pdf/2605.11603
- Students' awareness of GenAI's environmental impact (France, US, China). https://ideas.repec.org/p/hal/journl/hal-05630227.html
- Harvard Business School — *Quantifying and Closing the AI Sustainability Awareness Gap*. https://sustainable.harvard.edu/wp-content/uploads/2026/07/Quantifying-and-Closing-the-AI-Sustainability-Awareness-Gap-at-HBS.pdf
