# GreenFlow: start page (Revision 4, small change)

Date: 2026-12-06. Builds on Revision 3. Approved in chat.

## Intent
The app opens on a product start page (in the spirit of llmadvisor.johnkirima.com) that presents GreenFlow's two features. The user picks one and goes straight into it.

## Goals
- **Start page:** top bar (brand, "Problem" / "How it works" anchors, "Plan my work" button); a badge, a big headline with accent words and a one-line pitch; **two feature cards**: *Plan a workflow* → request form, *AI Wrapped* → upload screen; a **Problem** section with dataset findings (250× energy spread, reasoning effort); a **How it works** section (Planner → Engine → Reviewer → Say Less); a footer that says the figures are modelled estimates.
- **Background:** plain warm off-white with a faint green wash on every screen. The landscape (tree, water, roots) appears **only** in the world card beside the workflow.
- **Navigation:** the brand in any top bar returns to the start page (the workflow screen had no way back).

## Non-goals
- No router library (the app's existing `stage` state handles screens; browser Back is not wired).
- No new figures: every number comes from `AGENTS.md` findings or Revision 2 results.

## Approaches
1. **New `home` stage in `App.jsx`** (picked): one component, no dependency, fits how screens already switch.
2. React Router with URLs: Back button works, but adds a dependency and setup for little demo value.
