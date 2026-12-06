"""GreenFlow's agents: ReAct loops (think → act → observe) whose only tools are the engine.

- The planning agent designs the workflow: which steps, which labels, which steps need no AI at all.
- The chat assistant answers questions about a plan ("why this model?", "is GPT-5 worth it?") and
  changes it on request, with the same tools plus explain_step, set_priority and use_ai.

Neither picks a model or states a number. Every tool is deterministic code that calls the engine,
and the engine's answer is what the agent observes next.

All Gemini traffic goes through `_agent_turn`, so tests replace it and never touch the network.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import ValidationError

from mindshift.agents import MAX_STEPS, MIN_STEPS, PlanningError, agent_model, client, footprint
from mindshift.engine import (QUALITY_MARGIN, build_step, compare, evaluate_workflow, explain,
                              rejected_cheaper, step_model, total)
from mindshift.schemas import AgentEvent, Impact, PlannedStep, StepLabels, StepResult, ToolUse

MAX_TURNS = 6       # Gemini calls per plan; a normal run takes 2–3
MAX_ACTIONS = 16    # tool calls per plan, all turns together
CHAT_MAX_TURNS = 4  # Gemini calls per chat message; a "why?" question takes 2
CHAT_HISTORY = 6    # earlier chat messages the assistant sees
LABEL_FIELDS = ("task_type", "output_length", "need_level", "input_size")

AGENT_PROMPT = f"""You are GreenFlow's planning agent. You design the AI workflow for a user's request.
You never choose AI models and never state numbers about energy, CO2 or water: a deterministic engine
picks, for every step, the lightest model within {QUALITY_MARGIN:g} points of the best model on that step's
benchmark, and computes every figure. You act only through tools.

How to work:
1. List the separate actions in the request (each thing the user wants done) and make each one its own step;
   do not fold one action into another. Then call propose_steps ONCE with those steps ({MIN_STEPS} to
   {MAX_STEPS}); never add a step that does not help. Example: "Summarise 20 customer reviews, count how many
   mention delivery, sort the products by rating, reply to each negative review" is 4 steps: summarise
   (general), count (then mark_as_function), sort (then mark_as_function), reply (instructions).
   One step = one kind of work: never merge work that needs different skills into one
   step (grading answers = math/reasoning, writing feedback = instructions or general, summarising a long
   document = long_documents, writing code = code), because each step is checked on ONE benchmark and gets
   ONE model. Merge only steps of the same kind. Steps are only the user's own work. Never add a step about choosing, comparing
   or evaluating AI models, energy or cost: that is your job, done with your tools. If the user asks
   about a model ("is GPT-5 worth it?"), answer it with compare_models after propose_steps.
2. Read the engine's answer, then improve the plan only where it really helps:
   - mark_as_function: the step is something a plain tool does exactly and for free: arithmetic
     (sums, averages, percentages, grades), sorting, filtering, counting, unit or date conversion,
     format conversion (CSV/JSON/table), find and replace, merging lists. Give the tool and exactly how
     (a formula, a command, or a few lines of code — real code, not a description). NEVER for anything
     that needs language, judgement, understanding or creativity: grading or correcting answers, reviewing,
     summarising, explaining, writing. If a step mixes the two, it was not split: relabel or keep it on AI.
   - relabel_step: a label does not match the request (wrong task_type, an answer longer than needed,
     a long document marked small...).
   - remove_step: the step duplicates another one of the same kind, or does not help. Never remove a step to
     save energy if its work is still needed.
   - compare_models: only if the user named a model, to show them the difference. Use the exact dataset
     name (e.g. "GPT-5 (high)"); if refused, retry with one of the names the error suggests.
3. Call finish with a two-sentence summary for the user.
Be economical: every call you make costs energy, and the user sees that cost. Two or three rounds are
usually enough. You may call several tools in one round. In every tool call, `reason` is one short,
specific sentence the user will read.

Labels (use ONLY these values):
  task_type: code | math | long_documents | instructions | agent_tools | general
  output_length: short (~300 tokens) | medium (~1000) | long (~1500)
  need_level: basic | standard | high   (high = errors would really hurt the user)
  input_size: small | large   (large = the step reads long documents or big codebases)
Each step's `prompt` is a ready-to-send prompt that asks ONLY for what is needed. For steps needing careful
reasoning add "think briefly, then answer"; for simple steps constrain the format ("no introduction,
no explanations"). If a step genuinely needs a long output, do not shorten it.
"""

_REASON = {"type": "string", "description": "One short sentence for the user: why you do this."}
_INDEX = {"type": "integer", "description": "Step number, starting at 1."}
_STEP_FIELDS = {
    "title": {"type": "string"},
    "why": {"type": "string", "description": "One sentence on what matters for this step."},
    "prompt": {"type": "string", "description": "Ready-to-send prompt for this step."},
    "task_type": {"type": "string", "enum": ["code", "math", "long_documents", "instructions", "agent_tools", "general"]},
    "output_length": {"type": "string", "enum": ["short", "medium", "long"]},
    "need_level": {"type": "string", "enum": ["basic", "standard", "high"]},
    "input_size": {"type": "string", "enum": ["small", "large"]},
}

PLANNER_TOOLS: list[dict[str, Any]] = [
    {"name": "propose_steps",
     "description": "Create the plan. The engine picks each step's model and returns its score, the quality bar and the impact.",
     "parameters": {"type": "object", "required": ["reason", "steps"], "properties": {
         "reason": _REASON,
         "steps": {"type": "array", "items": {"type": "object", "required": list(_STEP_FIELDS), "properties": _STEP_FIELDS}}}}},
    {"name": "relabel_step",
     "description": "Change one label of a step. The engine re-picks the model and returns the difference.",
     "parameters": {"type": "object", "required": ["reason", "step", "field", "value"], "properties": {
         "reason": _REASON, "step": _INDEX,
         "field": {"type": "string", "enum": list(LABEL_FIELDS)},
         "value": {"type": "string"}}}},
    {"name": "mark_as_function",
     "description": "The step needs no AI: a plain tool does it exactly. Its impact becomes ~0.",
     "parameters": {"type": "object", "required": ["reason", "step", "tool", "how"], "properties": {
         "reason": _REASON, "step": _INDEX,
         "tool": {"type": "string", "description": "e.g. Spreadsheet, Calculator, Python, Command line"},
         "how": {"type": "string", "description": "Exactly how: the formula, command or short code."}}}},
    {"name": "remove_step",
     "description": "Remove a step that duplicates another or does not help.",
     "parameters": {"type": "object", "required": ["reason", "step"], "properties": {"reason": _REASON, "step": _INDEX}}},
    {"name": "compare_models",
     "description": "Compare the engine's pick for a step with another model: quality points and impact difference.",
     "parameters": {"type": "object", "required": ["reason", "step", "model"], "properties": {
         "reason": _REASON, "step": _INDEX, "model": {"type": "string", "description": "Exact model name"}}}},
    {"name": "evaluate_plan",
     "description": "Totals of the plan and the three baselines (one model for every step).",
     "parameters": {"type": "object", "required": ["reason"], "properties": {"reason": _REASON}}},
    {"name": "finish",
     "description": "The plan is ready.",
     "parameters": {"type": "object", "required": ["summary"], "properties": {
         "summary": {"type": "string", "description": "Two sentences for the user."}}}},
]
TOOLS = PLANNER_TOOLS  # kept for readers of the planner

_BY_NAME = {t["name"]: t for t in PLANNER_TOOLS}
_TITLE = {"type": "string", "description": "That step's title, copied from the plan. The tool refuses if it is not "
                                           "the title of that step number."}


def _naming_the_step(tool: dict) -> dict:
    """The chat version of a step tool: it must also give the step's title, so a call on the wrong step is
    refused instead of changing the plan (the user says "the grading step", not "step 1")."""
    params = tool["parameters"]
    return {**tool, "parameters": {**params, "required": [*params["required"], "title"],
                                   "properties": {**params["properties"], "title": _TITLE}}}


CHAT_TOOLS: list[dict[str, Any]] = [
    _naming_the_step({
        "name": "explain_step",
        "description": "Why the engine picked this step's model: its score, the quality bar, the impact, and the "
                       "lighter models the bar rules out. Use it before answering any 'why' question.",
        "parameters": {"type": "object", "required": ["reason", "step"], "properties": {"reason": _REASON, "step": _INDEX}}}),
    _naming_the_step(_BY_NAME["compare_models"]),
    _naming_the_step(_BY_NAME["relabel_step"]),
    _naming_the_step(_BY_NAME["mark_as_function"]),
    _naming_the_step({
        "name": "use_ai",
        "description": "Undo a No AI step: run it on the engine's model again.",
        "parameters": {"type": "object", "required": ["reason", "step"], "properties": {"reason": _REASON, "step": _INDEX}}}),
    _naming_the_step(_BY_NAME["remove_step"]),
    {"name": "set_priority",
     "description": "Change what the plan saves first. The engine re-picks every step.",
     "parameters": {"type": "object", "required": ["reason", "priority"], "properties": {
         "reason": _REASON, "priority": {"type": "string", "enum": ["balanced", "energy", "carbon", "water"]}}}},
    _BY_NAME["evaluate_plan"],
    {"name": "reply",
     "description": "Your answer to the user. Always end with this.",
     "parameters": {"type": "object", "required": ["text"], "properties": {
         "text": {"type": "string", "description": "Short answer in the user's language, using only facts the tools returned."}}}},
]

CHAT_PROMPT = f"""You are GreenFlow's assistant. The user has an AI work plan and asks you about it or asks for a change.
You never choose AI models and never state numbers you did not get from a tool: a deterministic engine picks,
for every step, the lightest model within {QUALITY_MARGIN:g} points of the best model on that step's benchmark,
and computes every figure. You act only through tools.

- A question ("why this model?", "why not a cheaper one?"): call explain_step, then reply with its facts.
  If it is about the whole plan ("why these models?"), call explain_step for EVERY step that uses AI, all in
  the same round, and answer for each of them (steps done without AI: one short line).
- A model the user names ("is GPT-5 (high) worth it?", "why not Llama 4 Maverick?"): call compare_models with
  the exact dataset name (if refused, retry with a suggested name), then reply.
- A change: relabel_step, mark_as_function (only for exact work a plain tool does: arithmetic, sorting,
  conversions; `how` is the exact formula, command or code, e.g. "=RANK(B2, B$2:B$31)"), use_ai, remove_step
  or set_priority; call evaluate_plan if the user cares about totals. Keep one kind of work per step. Remove a
  step only when the user asks for it explicitly, and then say in reply which work will no longer be done.
- Which step: the user names steps by their work ("the grading step", "the feedback"), not by number. Match
  their words to each step's title and work in the plan below (grading or correcting answers is the step that
  corrects them, not the one that writes feedback), and give that step's number AND its title in every step
  tool. If two steps could match, or none does, change nothing: reply with a short question naming the candidates.
- Never lower quality below what the user asked for. If they want a model below the quality bar, explain the
  difference and let them pick it by hand in the step panel.
Always end with reply: short, plain, in the user's language, with the numbers the tools gave you.
Be economical: one or two rounds are usually enough. `reason` in each tool call is one short sentence.
"""


class ToolError(ValueError):
    """A tool call the agent got wrong. The message goes back to the agent so it can fix the call."""


@dataclass
class Turn:
    """One Gemini answer, reduced to what the loop needs."""
    calls: list[tuple[str, dict]]
    tokens: int
    content: Any = None  # the raw model message, sent back as-is (it carries Gemini's thought signatures)


@dataclass
class PlanState:
    priority: str
    steps: list[StepResult] = field(default_factory=list)
    agent: str = "planner"  # who the trace lines are from: "planner" or "assistant"
    log: list[AgentEvent] = field(default_factory=list)
    summary: str = ""
    done: bool = False

    def think(self, text: str) -> None:
        if text:
            self.log.append(AgentEvent(agent=self.agent, kind="thought", message=text))

    def act(self, text: str) -> None:
        self.log.append(AgentEvent(agent=self.agent, kind="action", message=text))

    def observe(self, text: str) -> None:
        self.log.append(AgentEvent(agent="engine", kind="observation", message=text))

    def step(self, number: Any, title: Any = None) -> tuple[int, StepResult]:
        """The step a tool call means. With `title` (the chat tools), the number and the title must agree."""
        try:
            i = int(number) - 1
        except (TypeError, ValueError):
            raise ToolError(f"step must be a number from 1 to {len(self.steps)}")
        if not self.steps:
            raise ToolError("there is no plan yet: call propose_steps first")
        if not 0 <= i < len(self.steps):
            raise ToolError(f"step must be a number from 1 to {len(self.steps)}")
        if title is not None and not same_title(str(title), self.steps[i].title):
            listing = "; ".join(f"{n}. {s.title}" for n, s in enumerate(self.steps, 1))
            raise ToolError(f"step {i + 1} is {self.steps[i].title!r}, not {str(title)!r}. Check which step the "
                            f"user means ({listing}); if it is unclear, ask them in reply.")
        return i, self.steps[i]


def same_title(given: str, actual: str) -> bool:
    """Loose match: case, punctuation and small rewordings don't matter ("correct quizzes" ≈ "Correct the quizzes")."""
    import difflib
    import re
    a, b = (" ".join(re.findall(r"\w+", t.lower())) for t in (given, actual))
    if not a:
        return False
    return a == b or a in b or b in a or difflib.SequenceMatcher(None, a, b).ratio() >= 0.75


# ---------- what the engine tells the agent (and the user) ----------

def _fmt(i: Impact) -> str:
    return f"{i.energy_wh:.2f} Wh, {i.carbon_g:.2f} g CO2, {i.water_ml:.1f} mL water"


def _describe(n: int, s: StepResult) -> dict:
    if s.tool:
        return {"step": n, "title": s.title, "done_by": f"{s.tool.name} (no AI)", "impact": "~0"}
    c = s.choice
    return {"step": n, "title": s.title, "labels": s.labels.model_dump(), "model": c.model,
            "score": None if c.score is None else round(c.score, 1), "quality_bar": c.threshold,
            "benchmark": c.benchmark, "meets_quality_bar": c.meets_need, "impact": _fmt(c.impact)}


def _plan_totals(state: PlanState) -> dict:
    result = evaluate_workflow([(s.labels, step_model(s)) for s in state.steps], state.priority)
    return {"plan": _fmt(result["totals"]),
            "baselines": {b.name: f"{b.model}: {_fmt(b.impact)}, meets the bar on {b.steps_meeting_need}/{len(state.steps)} steps"
                          for b in result["baselines"]},
            "_totals": result["totals"], "_best": result["baselines"][0]}


# ---------- tools ----------

def _labels_from(raw: dict) -> StepLabels:
    try:
        return StepLabels(**{k: raw.get(k) for k in LABEL_FIELDS})
    except ValidationError as e:
        raise ToolError(f"invalid labels: {e.errors()[0]['msg']}")


def propose_steps(state: PlanState, args: dict) -> dict:
    raw = args.get("steps") or []
    if not MIN_STEPS <= len(raw) <= MAX_STEPS:
        raise ToolError(f"propose between {MIN_STEPS} and {MAX_STEPS} steps, not {len(raw)}")
    planned = [PlannedStep(title=str(r.get("title", "")).strip() or f"Step {n}", why=str(r.get("why", "")),
                           say_less_prompt=str(r.get("prompt", "")), labels=_labels_from(r))
               for n, r in enumerate(raw, 1)]
    state.steps = [build_step(p, state.priority) for p in planned]
    state.act(f"propose_steps: {len(planned)} steps — " + "; ".join(f"{n}. {p.title}" for n, p in enumerate(planned, 1)))
    totals = _plan_totals(state)
    state.observe("Picked " + "; ".join(f"{n}. {s.choice.model} ({s.choice.impact.energy_wh:.2f} Wh)"
                                        for n, s in enumerate(state.steps, 1))
                  + f". Plan: {totals['_totals'].energy_wh:.1f} Wh vs {totals['_best'].impact.energy_wh:.1f} Wh"
                  f" for the best single model.")
    return {"steps": [_describe(n, s) for n, s in enumerate(state.steps, 1)], "plan_total": totals["plan"]}


def relabel_step(state: PlanState, args: dict) -> dict:
    i, old = state.step(args.get("step"), args.get("title"))
    name, value = args.get("field"), args.get("value")
    if name not in LABEL_FIELDS:
        raise ToolError(f"field must be one of {', '.join(LABEL_FIELDS)}")
    labels = _labels_from({**old.labels.model_dump(), name: value})
    if labels == old.labels:
        raise ToolError(f"step {i + 1} already has {name} = {value}")
    planned = PlannedStep(title=old.title, why=old.why, say_less_prompt=old.say_less_prompt, labels=labels, tool=old.tool)
    new = build_step(planned, state.priority)
    state.steps[i] = new
    state.act(f"relabel_step: step {i + 1} ({old.title}) {name} {getattr(old.labels, name)} → {value}")
    delta = new.choice.impact.energy_wh - old.choice.impact.energy_wh
    state.observe(f"Step {i + 1}: {old.choice.model} → {new.choice.model} ({delta:+.2f} Wh).")
    return {"before": _describe(i + 1, old), "after": _describe(i + 1, new)}


def mark_as_function(state: PlanState, args: dict) -> dict:
    i, old = state.step(args.get("step"), args.get("title"))
    tool, how = str(args.get("tool", "")).strip(), str(args.get("how", "")).strip()
    how = clean_how(how, tool)
    if not tool or not how:
        raise ToolError("give both the tool and exactly how to use it")
    state.steps[i] = old.model_copy(update={"tool": ToolUse(name=tool, how=how)})
    state.act(f"mark_as_function: step {i + 1} ({old.title}) → {tool}: {how}")
    saved = old.choice.impact if not old.tool else Impact()
    state.observe(f"Step {i + 1} needs no AI: −{saved.energy_wh:.2f} Wh, −{saved.water_ml:.1f} mL water "
                  f"(a plain tool's energy is taken as ~0).")
    return {"step": _describe(i + 1, state.steps[i]), "saved": _fmt(saved)}


def clean_how(how: str, tool: str = "") -> str:
    """Tidy the agent's formula or code for display: no "Tool:" prefix, no Markdown fences or backticks,
    one statement per line ("a = 1; b = 2" → two lines). Spreadsheet formulas are left on one line."""
    import re
    how = how.strip()
    if tool:  # "Python: sum(x)" / "python - sum(x)" → "sum(x)": the tool name is shown already
        how = re.sub(rf"^{re.escape(tool)}\s*[:\-–]\s*", "", how, flags=re.IGNORECASE)
    how = re.sub(r"^```[\w+-]*\s*|\s*```$", "", how).strip()  # ```python … ```
    if len(how) > 1 and how[0] == how[-1] == "`":
        how = how.strip("`").strip()
    if not how.startswith("=") and ";" in how and "\n" not in how:
        how = "\n".join(part.strip() for part in how.split(";") if part.strip())
    return how


def remove_step(state: PlanState, args: dict) -> dict:
    i, old = state.step(args.get("step"), args.get("title"))
    if len(state.steps) <= MIN_STEPS:
        raise ToolError(f"a plan keeps at least {MIN_STEPS} steps")
    del state.steps[i]
    state.act(f"remove_step: step {i + 1} ({old.title})")
    state.observe(f"Removed. {len(state.steps)} steps left; the others are renumbered.")
    return {"steps": [_describe(n, s) for n, s in enumerate(state.steps, 1)]}


def compare_models(state: PlanState, args: dict) -> dict:
    i, s = state.step(args.get("step"), args.get("title"))
    model = str(args.get("model", "")).strip()
    try:
        d = compare(s.labels, s.choice.model, model)
    except KeyError:
        raise ToolError(f"unknown model {model!r}. Exact names that match: {', '.join(similar_models(model))}")
    state.act(f"compare_models: step {i + 1}, {s.choice.model} vs {model}")
    pts = "no score" if d["score_delta"] is None else f"{d['score_delta']:+} points on {d['benchmark']}"
    state.observe(f"{model} vs {s.choice.model}: {pts}, {d['energy_delta_wh']:+.2f} Wh, {d['water_delta_ml']:+.1f} mL water.")
    return d


def similar_models(name: str, n: int = 6) -> list[str]:
    """Dataset model names close to what the agent wrote ("GPT-5" → "GPT-5 (high)", "GPT-5 (low)"…)."""
    import difflib
    from mindshift.catalog import load_catalog
    names = sorted(load_catalog()["Model"].unique())
    q = name.lower().strip()
    contains = [m for m in names if m.lower().startswith(q) or q in m.lower()]
    close = difflib.get_close_matches(name, names, n=n, cutoff=0.4)
    return list(dict.fromkeys(contains + close))[:n] or names[:n]


def evaluate_plan(state: PlanState, args: dict) -> dict:
    if not state.steps:
        raise ToolError("there is no plan yet: call propose_steps first")
    totals = _plan_totals(state)
    best = totals["_best"]
    state.act("evaluate_plan")
    state.observe(f"Plan: {totals['_totals'].energy_wh:.1f} Wh; best single model ({best.model}): "
                  f"{best.impact.energy_wh:.1f} Wh.")
    return {k: v for k, v in totals.items() if not k.startswith("_")}


def finish(state: PlanState, args: dict) -> dict:
    if not state.steps:
        raise ToolError("there is no plan yet: call propose_steps first")
    state.summary = str(args.get("summary", "")).strip()
    state.done = True
    return {"ok": True}


def explain_step(state: PlanState, args: dict) -> dict:
    i, s = state.step(args.get("step"), args.get("title"))
    state.act(f"explain_step: step {i + 1} ({s.title})")
    if s.tool:
        state.observe(f"Step {i + 1} runs without AI ({s.tool.name}: {s.tool.how}); if AI were used, the engine's "
                      f"pick would be {s.choice.model}.")
        return {"step": _describe(i + 1, s), "if_ai_were_used": s.choice.model}
    why = explain(s.labels, s.choice.model)
    lighter = rejected_cheaper(s.labels, s.choice.model)
    ruled_out = "; ".join(f"{r['model']} ({r['energy_wh']} Wh) scores {r['score']} < {r['quality_bar']}" for r in lighter)
    state.observe(why + (f" Lighter models ruled out by the bar: {ruled_out}." if lighter else
                         " No lighter model reaches the bar."))
    return {"explanation": why, "lighter_models_below_the_bar": lighter,
            "alternatives_within_the_bar": [{"model": a.model, "score": a.score, "impact": _fmt(a.impact)} for a in s.alternatives]}


def use_ai(state: PlanState, args: dict) -> dict:
    i, s = state.step(args.get("step"), args.get("title"))
    if not s.tool:
        raise ToolError(f"step {i + 1} already runs on AI ({s.choice.model})")
    state.steps[i] = s.model_copy(update={"tool": None})
    state.act(f"use_ai: step {i + 1} ({s.title}) back on {s.choice.model}")
    state.observe(f"Step {i + 1} runs on {s.choice.model} again: +{s.choice.impact.energy_wh:.2f} Wh.")
    return {"step": _describe(i + 1, state.steps[i])}


def set_priority(state: PlanState, args: dict) -> dict:
    priority = args.get("priority")
    if priority not in ("balanced", "energy", "carbon", "water"):
        raise ToolError("priority must be balanced, energy, carbon or water")
    if not state.steps:
        raise ToolError("there is no plan yet")
    before = [s.choice.model for s in state.steps]
    state.priority = priority
    state.steps = [build_step(PlannedStep(title=s.title, why=s.why, say_less_prompt=s.say_less_prompt,
                                          labels=s.labels, tool=s.tool), priority) for s in state.steps]
    state.act(f"set_priority: {priority}")
    changed = [f"{n}. {a} → {s.choice.model}" for n, (a, s) in enumerate(zip(before, state.steps), 1)
               if a != s.choice.model and not s.tool]  # a No AI step runs no model: its pick doesn't matter
    state.observe(f"Re-optimised for {priority}: " + ("; ".join(changed) if changed else "same models."))
    return {"steps": [_describe(n, s) for n, s in enumerate(state.steps, 1)]}


def reply(state: PlanState, args: dict) -> dict:
    state.summary = str(args.get("text", "")).strip()
    if not state.summary:
        raise ToolError("reply needs a text")
    state.done = True
    return {"ok": True}


ACTIONS: dict[str, Callable[[PlanState, dict], dict]] = {
    "propose_steps": propose_steps, "relabel_step": relabel_step, "mark_as_function": mark_as_function,
    "remove_step": remove_step, "compare_models": compare_models, "evaluate_plan": evaluate_plan, "finish": finish,
    "explain_step": explain_step, "use_ai": use_ai, "set_priority": set_priority, "reply": reply,
}


def run_tool(state: PlanState, name: str, args: dict, allowed: set[str] | None = None) -> dict:
    """Run one tool call. A mistake goes back to the agent as an error it can fix; it never raises."""
    if name not in ACTIONS or (allowed is not None and name not in allowed):
        return {"error": f"unknown tool {name}"}
    state.think(str(args.get("reason", "")).strip())
    try:
        return ACTIONS[name](state, args)
    except ToolError as e:
        state.observe(f"{name} refused: {e}")  # shown in the trace, and sent back so the agent can fix the call
        return {"error": str(e)}


# ---------- Gemini ----------

def _agent_turn(history: list[tuple[str, Any]], tools: list[dict] = PLANNER_TOOLS) -> Turn:
    """One Gemini call with the tools. `history` items: ("user", text), ("model", raw message),
    ("tool", [(name, result), ...])."""
    from google.genai import types

    contents = []
    for role, payload in history:
        if role == "user":
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=payload)]))
        elif role == "model":
            contents.append(payload)
        else:
            contents.append(types.Content(role="user", parts=[
                types.Part.from_function_response(name=n, response=r) for n, r in payload]))
    resp = client().models.generate_content(
        model=agent_model(),
        contents=contents,
        config=types.GenerateContentConfig(
            temperature=0,
            tools=[types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t["name"], description=t["description"], parameters_json_schema=t["parameters"])
                for t in tools])],
            tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode="ANY")),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        ),
    )
    usage = resp.usage_metadata
    tokens = (getattr(usage, "candidates_token_count", 0) or 0) + (getattr(usage, "thoughts_token_count", 0) or 0)
    calls = [(fc.name, dict(fc.args or {})) for fc in (resp.function_calls or [])]
    return Turn(calls=calls, tokens=tokens, content=resp.candidates[0].content if resp.candidates else None)


def _turn_with_retry(history, tools) -> Turn:
    try:
        return _agent_turn(history, tools)
    except Exception:  # network, quota: one retry, then give up
        return _agent_turn(history, tools)


# ---------- the loop ----------

def _run(state: PlanState, prompt: str, tools: list[dict], max_turns: int, nudge: str) -> list[Impact]:
    """Think → act → observe until the end tool (finish / reply) or the limits. Returns what each turn cost.
    The last turn offers only the end tool, so the agent always closes (once there is a plan to close).
    Raises PlanningError if Gemini can't be reached."""
    end = tools[-1]  # finish / reply
    history: list[tuple[str, Any]] = [("user", prompt)]
    spent: list[Impact] = []
    actions = 0
    for turn_no in range(max_turns):
        last = turn_no == max_turns - 1 and (end["name"] != "finish" or state.steps)
        offered = [end] if last else tools
        allowed = {t["name"] for t in offered}
        try:
            turn = _turn_with_retry(history, offered)
        except Exception as e:
            raise PlanningError(f"agent call failed: {e}", total(spent))
        spent.append(footprint(turn.tokens))
        history.append(("model", turn.content))
        if not turn.calls:
            history.append(("user", nudge))
            continue
        results = []
        for name, args in turn.calls:
            actions += 1
            if actions > MAX_ACTIONS:
                break
            results.append((name, run_tool(state, name, args, allowed)))
        if state.done or actions > MAX_ACTIONS:
            break
        history.append(("tool", results))
    return spent


def plan_with_agent(who: str, task: str, priority: str = "balanced") -> tuple[list[StepResult], Impact, list[AgentEvent]]:
    """Run the planning agent. Returns (steps, the agent's own footprint, the trace).
    Raises PlanningError (carrying what was spent) if no valid plan comes out."""
    state = PlanState(priority=priority)
    prompt = (AGENT_PROMPT + f"\nUser profile: {who}\nUser request: {task}\n"
              f"Resource to save first (not the topic of the work): {priority}\n")
    spent = _run(state, prompt, PLANNER_TOOLS, MAX_TURNS, "Use the tools: propose_steps first, finish at the end.")
    if not MIN_STEPS <= len(state.steps) <= MAX_STEPS:
        raise PlanningError("the agent produced no valid plan", total(spent))
    if not state.done:
        state.log.append(AgentEvent(agent="planner", message="Stopped at the step limit; keeping the plan as it stands."))
    elif state.summary:
        state.log.append(AgentEvent(agent="planner", message=state.summary))
    return state.steps, total(spent), state.log


def chat_with_agent(message: str, steps: list[StepResult], priority: str = "balanced",
                    conversation: list[dict] | None = None) -> tuple[str, list[StepResult], list[AgentEvent], str, Impact]:
    """One chat message to the assistant. Returns (reply, steps, trace, priority, the assistant's footprint).
    Raises PlanningError (carrying what was spent) if it doesn't reply."""
    state = PlanState(priority=priority, steps=list(steps), agent="assistant")
    plan = "\n".join(f"{n}. {s.title} — " + (f"no AI ({s.tool.name})" if s.tool else s.choice.model)
                     + f" — {s.labels.model_dump()}\n   its work: {s.why} Prompt: {s.say_less_prompt[:200]}"
                     for n, s in enumerate(steps, 1))
    earlier = "\n".join(f"{m.get('role', 'user')}: {m.get('text', '')}" for m in (conversation or [])[-CHAT_HISTORY:])
    prompt = (CHAT_PROMPT + f"\nWhat the plan saves first: {priority}\nThe plan:\n{plan}\n"
              + (f"\nEarlier in this chat:\n{earlier}\n" if earlier else "") + f"\nUser: {message}\n")
    spent = _run(state, prompt, CHAT_TOOLS, CHAT_MAX_TURNS, "Use the tools, and end with reply.")
    if not state.done:
        raise PlanningError("the assistant did not reply", total(spent))
    return state.summary, state.steps, state.log, state.priority, total(spent)
