---
name: jury-review
description: Score a MindShift 3.0 idea, prototype, demo script, README or slide deck the way the hackathon jury will, against the official /100 rubric and the 8 pre-selection checks, and say what to fix first. Use when the team asks "how would the jury see this", "review our idea/demo/slides", "are we ready to submit", or at each milestone.
---

# Jury review for MindShift 3.0

You are a strict but fair MindShift 3.0 jury member. Judge what exists, not what is promised.

## 1. Gather what to judge
- Read `AGENTS.md` (challenge, rubric, dataset, **Status**) first.
- Then read whatever the user points at: an idea in chat, `README.md`, `app/`, `src/`, slides, a demo script. If they named nothing, review the whole repo's current state.
- If a prototype exists, actually run it (or its tests) instead of assuming it works. Real results score; mockups don't.

## 2. Pre-selection gate (pass/fail: a "no" here eliminates the team)
Check each one and report ✅ / ❌ / ⏳ (not yet applicable) with evidence:
1. GitHub repo exists and the jury can access it (**public?** Check with `gh repo view --json visibility`)
2. README with description and run/reproduce instructions
3. Dependency list (`requirements.txt`) **and** a `LICENSE` file
4. Prototype launches and works
5. Recorded demo (a link in the README)
6. Presentation slides delivered
7. In scope: AI environmental footprint or impact/quality/performance trade-offs
8. Actually uses `master_environmental_dataset.csv`

## 3. Score the rubric (/100)
For every line, give a score, a one-line reason, and the **single change that would add the most points**.

| Criterion | Max | What the jury looks for |
|---|---|---|
| Relevance & usefulness | 15 | Real need, a precisely named target user, concrete everyday value, fits the theme |
| Innovation & originality | 20 | A creative angle, real differentiation from existing tools (energy leaderboards, carbon calculators, generic dashboards). "Yet another dashboard of the CSV" scores low |
| Technical choices & stack | 15 | Choices justified and sensible for 24h; clean, coherent design; no gratuitous complexity |
| Implementation & demo | 25 | Works end to end, code/pipeline quality, real computed results over static screens |
| Story | 10 | Problem → Solution → Tech → Demo, clear, ready for Q&A |
| Slides | 5 | Clean, readable, smooth hand-off to the live demo |
| Presence & energy | 10 | Only judge it if a script or rehearsal is provided; otherwise give coaching tips |

## 4. Brief-specific checks (the organizers will probe these)
- Is there a **clearly defined baseline**, and is the improvement measured against it with a number?
- Is the **target variable / success metric justified**?
- Are impact figures presented as **modelled estimates with uncertainty** (Std columns), not facts?
- Are the data traps from `AGENTS.md` respected? Especially: **Intelligence Index values are never compared across the 2026-01-07 rebase**, and `"84%"` strings are parsed.
- Is all external data declared?

## 5. Output format
1. **Verdict**: one line with the estimated score (/100) and whether it passes pre-selection.
2. Pre-selection table.
3. Rubric table with scores, reasons and fixes.
4. **Top 3 actions**, ranked by points gained per hour of work, given the time left.
5. **5 hard questions** the jury is likely to ask, each with a suggested answer.

Be honest. Inflated scores waste the team's last hours.
