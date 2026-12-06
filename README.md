# MINDSHIFT 3.0: GreenFlow

> Anyone who uses AI (developer, teacher, student, startup) can plan their work with, for every step, a model within 3 points of the best one on that task, and the lightest of those, so they cut the energy, carbon and water of their AI use **without losing the quality they need**.

Built in 24 hours at **MindShift 3.0** (GDSC ENET'Com, 5–6 Dec 2026), a hackathon on AI and environmental sustainability, by team **Solo Leveling**.

**Live demo:** https://wheels-new-casio-negotiations.trycloudflare.com (served from our laptop during the event: it works only while the demo machine is running)

**Demo video:** [docs/demo.mp4](docs/demo.mp4) ([direct download](https://github.com/azizkchaou/MINDSHIFT3.0/raw/main/docs/demo.mp4))

## The problem
People use one big model, at maximum reasoning, for everything. In the provided dataset (latest snapshot, 2026-11-18):
- energy per request varies **~250×** between models (0.11 Wh → 27.9 Wh);
- reasoning level is a hidden cost: GPT-5 goes from 3.2 Wh (minimal) to 21.7 Wh (high);
- **33 of the 43 models** with an Intelligence Index score are beaten by a model at least as smart that uses less energy.

Much of AI's footprint pays for capacity nobody needed.

## Who it's for
Everyday AI users: developers, teachers, students and small teams who choose a model by habit.

## Our solution
- **Planner**: describe who you are and what you want to do. Agents split it into steps; for each step the engine picks the lowest-footprint model that meets the step's quality need, and writes a **Say Less** prompt (lower reasoning for reasoning models, shorter answers for the others).
- **Ask GreenFlow**: a chat assistant beside the plan. Ask why a model was chosen, compare a model you know ("is GPT-5 (high) worth it?"), or ask for a change ("do the ranking in Excel", "save water first"). It is a ReAct agent with the same engine tools: it checks the facts before answering, and shows what each answer cost.
- **Living world**: a tree (CO2), the sea (water) and city lights (energy) react to every edit of the workflow, next to the baselines, from one run to a class of 30 for a year.
- **AI Wrapped**: upload your Claude/ChatGPT export and see your real footprint, your habits, and what you could have saved at the same quality.

Principle: **AI understands, code calculates.** The planning agent is a ReAct loop (think → act → observe) whose only tools are the deterministic engine: it proposes steps, relabels them, and turns steps a plain tool does exactly (averages, sorting, conversions…) into **No AI** steps. It never picks a model or writes a number; the engine over the dataset makes every choice and computes every figure, and the agent reads the engine's answers before its next move.

## Results compared with the baseline
Engine run on 10 hand-labelled requests (`data/eval_requests.json`, reproduce with `python scripts/results_table.py`). Baselines run every step on one model with long answers. "Best single model" = the one model that meets the most steps' bar with the least energy. The bar for a step is the best model's score on that step's benchmark minus 3 points.

| Persona | Request | Plan energy (Wh) | CO2 (g) | Water (mL) | Steps below need | Model choice alone (vs best single, same lengths) | + Say Less (vs best single, long answers) | vs GPT-5 (high) | vs GPT-5 mini (medium) |
|---|---|---|---|---|---|---|---|---|---|
| Developer | Fix a race condition in my Go server, then add a regression test | 7.82 ± 5.36 | 2.66 | 36.1 | 0 | 0.0% | 22.7% | 81.7% | -7.1% (meets 0/2) |
| Developer | Write a SQL query for monthly revenue and explain it to my manager | 8.11 ± 4.52 | 2.61 | 39.9 | 0 | 78.0% | 81.0% | 81.0% | -11.1% (meets 0/2) |
| Developer | Build a script that calls an API, retries on failure and logs errors | 22.12 ± 12.13 | 7.32 | 105.4 | 0 | -48.8% | -18.1% | 65.4% | -102.0% (meets 0/3) |
| Teacher | Course on climate change from 3 research papers, with a quiz, for the exam | 34.74 ± 13.59 | 11.42 | 166.9 | 0 | 43.5% | 45.7% | 45.7% | -217.3% (meets 0/3) |
| Teacher | Grade 30 short essays against a rubric and write feedback | 17.42 ± 9.29 | 5.78 | 82.9 | 0 | 52.7% | 59.1% | 59.1% | -138.7% (meets 0/2) |
| Teacher | Make 5 math exercises with step-by-step solutions | 18.71 ± 10.14 | 6.16 | 89.7 | 0 | 53.4% | 56.1% | 56.1% | -156.4% (meets 0/2) |
| Student | Understand recursion before tomorrow's exam | 10.70 ± 5.20 | 3.39 | 53.5 | 0 | 73.4% | 74.9% | 74.9% | -46.6% (meets 0/2) |
| Student | Summarize a 40-page report and draft my presentation outline | 14.91 ± 4.45 | 4.92 | 71.3 | 0 | 24.2% | 45.7% | 65.0% | -104.3% (meets 0/2) |
| Student | Solve my calculus homework and check my answers | 9.88 ± 4.31 | 2.96 | 52.1 | 0 | 0.0% | 20.9% | 76.8% | -35.3% (meets 0/2) |
| Startup CTO | Classify support tickets then draft replies | 20.01 ± 9.97 | 6.55 | 96.5 | 0 | 50.2% | 53.1% | 53.1% | -174.1% (meets 0/2) |
| **Mean** | 10 requests | 16.44 | 5.38 | 79.4 | 0 | 33% | 44% | 66% | -99% |

- **0 steps below the bar** in GreenFlow's plans: every step runs on a model within 3 points of the best one for that task.
- Two levers, reported separately: **model choice alone** (same answer lengths as the plan) and **+ Say Less** (shorter answers; counts only if the model follows the prompt). Long-answer baselines include both.
- Quality first means GreenFlow sometimes spends *more* than a cheaper fixed choice. GPT-5 mini (medium) uses less energy on every request, but it reaches the bar on **0** of these steps. When the best single model already sits within 3 points on most steps (e.g. Kimi K2 Thinking on the API script, 2/3 steps), it can be cheaper than the plan and still miss a step.
- Uncertainty: ± is the sum of the dataset's `Std Combined` values per step (conservative). All impacts are **modelled estimates**, not measurements.
- Planning itself costs energy (≈ 1.6 Wh per call, estimated from the dataset's Gemini 2.5 Flash row); the app shows after how many runs a plan pays for itself.

## Architecture
```
React (Vite, React Flow, SVG world)  ──JSON──▶  FastAPI
                                                 ├─ react_agent.py  planning agent: ReAct loop, Gemini function calling, engine-only tools
                                                 ├─ agents.py  Gemini (gemini-3.5-flash-lite): one-shot Planner + Reviewer (the agent's fallback), Assistant
                                                 ├─ engine.py  model choice, impacts, baselines (pandas, no LLM)
                                                 ├─ catalog.py latest snapshot, one row per model × host × length
                                                 └─ wrapped.py chat-export parsing and replay
```
Python for the data (the dataset loader and tests already existed), React for an interface that reacts instantly. Editing a workflow never calls an LLM.

## Run it
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# put master_environmental_dataset.csv at the repo root (see "Data")
copy .env.example .env      # then paste your Gemini API key (macOS/Linux: cp)
python run.py               # builds the React app when needed (needs Node.js), opens http://localhost:8000
```

### Share a public link (demo)
`python run.py --tunnel` also opens a [Cloudflare quick tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/) and prints a public HTTPS link (`https://<random>.trycloudflare.com`) that serves the app and API from your machine. No account is needed, only `cloudflared` (`winget install --id Cloudflare.cloudflared`).

- The link works only while `run.py` is running, and it changes on every start.
- Anyone with the link uses your Gemini key's quota: share it only with the jury, and stop it after the demo.
- Other options: `--port 8001` (if 8000 is taken), `--no-browser`.

Tests: `pytest`

Demo chat history for AI Wrapped: `python scripts/make_demo_conversations.py` → `exports/demo/conversations.json`.

## Data
- `master_environmental_dataset.csv` (59,926 rows × 109 columns) is provided by the organizers. It's too large for git: place it at the repo root.
- `data/sample_latest_snapshot.csv` is a 165-row sample (latest snapshot), committed for quick tests.
- Load the data with `mindshift.data.load_dataset()`. It handles the dataset's format quirks: dates, `"84%"` strings, the Intelligence Index rebase.

## Declaration of external data and tools
- **Gemini API** (`gemini-3.5-flash-lite`; `gemini-2.5-flash` is closed to new keys) runs the agents. Their footprint is **estimated** from the dataset's closest row, "Gemini 2.5 Flash (Vertex)".
- **Assumption**: one smartphone charge ≈ 15 Wh (AI Wrapped equivalence).
- **Assumption**: a **No AI** step (a spreadsheet formula, a short script) is counted as ≈ 0 Wh, 0 g CO2, 0 mL water. The dataset has no figures for local tools; their energy is negligible next to an LLM call. Baselines still run every step on one model.
- **Assumption**: replies shorter than 300 tokens are priced like a 300-token reply (the dataset's smallest length), so AI Wrapped totals for many tiny replies are an upper bound.
- **Synthetic data**: the AI Wrapped demo uses a team member's real Claude export plus **100 synthetic conversations** generated by `scripts/make_demo_conversations.py` (flagged `"synthetic": true`, shown with a "demo data" badge).
- **Say Less** savings assume the model follows the prompt's length/reasoning instruction; the dataset doesn't measure that.
- AI assistants used during development: Claude Code, Codex, ChatGPT.

## Demo
- Live app: https://wheels-new-casio-negotiations.trycloudflare.com
- Recorded demo video: [docs/demo.mp4](docs/demo.mp4) ([direct download](https://github.com/azizkchaou/MINDSHIFT3.0/raw/main/docs/demo.mp4))
- No chat export? On the AI Wrapped page, click **Try it with demo data** (100 synthetic conversations).

## Team
**Solo Leveling**
<!-- Names and roles. -->

## License
MIT. See [LICENSE](LICENSE).
