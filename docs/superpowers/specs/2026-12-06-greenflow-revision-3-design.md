# GreenFlow: Revision 3 (balanced search, living world, agents at work)

Date: 2026-12-06. Builds on Revision 2.

## Intent
- The first screen asks only for the work. GreenFlow searches for the best balanced combination itself.
- While it plans, the user sees the agents working.
- The world is alive all the time, and the amount of movement shows the footprint.

## Goals
1. **Balanced priority, the default.** Among the models within 3 points of the best (Revision 2 rule), pick the lowest **balanced footprint**.
   - **Balanced footprint:** energy / median energy + CO₂ / median CO₂ + water / median water. The medians are taken over every model at that answer length, so each resource counts equally.
   - **Landing page:** no Save-first choice.
   - **Result screen switch:** Balanced (default) / Energy / CO₂ / Water.
   - **Headline under Balanced:** the energy saving, plus small CO₂ and water figures.
2. **Agents at work.** Between "Plan my work" and the result, a full-screen sequence shows the agents.
   - **While waiting for the API:** a "thinking" line per agent with a pulse animation, in fixed generic wording that states no results: "Planner is reading your request…", "Engine is comparing the models in the dataset…", "Reviewer is checking the quality each step needs…".
   - **Once the answer arrives:** the real `agent_log` lines are replayed one by one (about 0.5 s each), then the workflow and the world appear. No invented content.
3. **Living world.** The SVG is rebuilt and loops forever; nothing falls once and stops.
   - **CO₂:** smoke rises from factory chimneys. The number of puffs per cycle is proportional to CO₂.
   - **Energy:** sparks travel along power lines from the factories. Their number and speed are proportional to energy.
   - **Water:** an underground reserve sits around the tree's roots, with a gentle ripple. Its level drops in proportion to water used.
   - **Tree:** it sways in the wind and its canopy stays full.
   - **Scale and comparison:** both faces of the flip card use the same scale. The legend explains the units (e.g. 1 smoke puff = X g CO₂).
   - **Reduced motion:** with `prefers-reduced-motion`, everything is static at the same counts.
4. **Node area:** a new background, a dot grid on a soft paper tone (React Flow `<Background>`), so the cards stand out.

## Non-goals
No change to the 3-point rule, AI Wrapped or the step cap.

## Anti-goals
- Fake agent messages that pretend to be results.
- Animation that hides the numbers. The readouts with ± stay visible.

## Backend changes
- **`Priority`** gains `"balanced"`, which becomes the default for `/api/plan`, `/api/evaluate` and `/api/rebuild`.
- **`engine`:** a `_balanced(rows)` column helper, and `find_models` sorts by it when the priority is balanced.
- **Assistant:** may also set `balanced`.

## Calls I made (check them)
- Normalisation by the median at the same answer length.
- The replay speed is about 0.5 s per line.
- CO₂ is shown by smoke, so the falling-leaf effect is removed.
