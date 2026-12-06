"""The LLM agents. They only produce labels and text; every number comes from the engine.

All calls go through `_generate`, so tests replace it and never touch the network.
"""
from __future__ import annotations

import json
import os

from typing import Literal

from pydantic import BaseModel, ValidationError

from mindshift.data import REPO_ROOT
from mindshift.engine import build_step, compare, impact_for_tokens, total
from mindshift.schemas import AgentEvent, Impact, Plan, PlannedStep, StepLabels, StepResult

# gemini-2.5-flash (the dataset's model) is closed to new API keys; the lightest available model runs
# the agents, and its footprint is ESTIMATED from the closest dataset row.
DEFAULT_AGENT_MODEL = "gemini-3.5-flash-lite"


def agent_model() -> str:
    return os.environ.get("GEMINI_MODEL", DEFAULT_AGENT_MODEL)

AGENT_DATASET_MODEL = "Gemini 2.5 Flash (Vertex)"
MIN_STEPS, MAX_STEPS = 2, 12


class PlanningError(RuntimeError):
    """The agent could not produce a valid answer after one retry."""

    def __init__(self, message: str = "", spent: Impact | None = None):
        super().__init__(message)
        self.spent = spent or Impact()  # what the failed attempt already cost


_client = None


def client():
    """The Gemini client, created on first use (the key is read from .env at the repo root)."""
    global _client
    if _client is None:
        from google import genai
        from dotenv import load_dotenv
        load_dotenv(REPO_ROOT / ".env")
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    return _client


def _generate(prompt: str, schema: type[BaseModel]):
    """One Gemini call with structured JSON output. Returns the raw SDK response."""
    from google.genai import types

    return client().models.generate_content(
        model=agent_model(),
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json", response_schema=schema, temperature=0),
    )


def footprint(output_tokens: int) -> Impact:
    """Footprint of an agent call, from the dataset row of the model the agents run on."""
    return impact_for_tokens(AGENT_DATASET_MODEL, max(int(output_tokens or 0), 1))


def call_json(prompt: str, schema: type[BaseModel], check=None) -> tuple[BaseModel, Impact]:
    """Call the LLM, parse into ``schema``, run ``check`` (raises ValueError if invalid). One retry."""
    spent = []
    for _ in range(2):
        try:
            resp = _generate(prompt, schema)
        except Exception:  # network, quota, missing key: same as a bad answer
            continue
        spent.append(footprint(getattr(resp.usage_metadata, "candidates_token_count", 0)))
        try:
            obj = schema.model_validate_json(resp.text)
            if check:
                check(obj)
            return obj, total(spent)
        except (ValidationError, ValueError, json.JSONDecodeError):
            continue
    raise PlanningError("invalid answer twice")


PLANNER_PROMPT = """You plan AI work for a user. Split their request into steps.
Use as many steps as the work genuinely needs ({min} to {max}); never add a step that does not help.
If the request says how serious or how long the work is, reflect it in need_level and output_length.
For each step give:
- title: what the user does at this step (short)
- why: one sentence on what matters for this step
- say_less_prompt: a ready-to-send prompt for this step that asks ONLY for what is needed.
  For steps needing careful reasoning, add "think briefly, then answer". For simple steps,
  constrain the format ("answer with the label only", "no introduction, no explanations").
  If a step genuinely needs a long output (e.g. writing a full course), do not shorten it.
- labels, using ONLY these values:
  task_type: code | math | long_documents | instructions | agent_tools | general
  output_length: short (~300 tokens) | medium (~1000) | long (~1500)
  need_level: basic | standard | high   (high = errors would really hurt the user)
  input_size: small | large   (large = the step reads long documents or big codebases)
Never name an AI model and never give numbers about energy.

Example 1 — Developer: "Fix a race condition in my Go server, then write a test for it."
-> 1 "Find the race condition" code/medium/high/large; 2 "Write a regression test" code/short/standard/small

Example 2 — Teacher: "Course on climate change from 3 papers, with a quiz, for the exam."
-> 1 "Extract key findings from the papers" long_documents/medium/high/large;
   2 "Write the course" general/long/standard/small; 3 "Create the quiz" instructions/short/standard/small

User profile: {who}
User request: {task}
Resource to save first (not the topic of the work): {priority}
"""


def _check_plan(plan: Plan) -> None:
    if not MIN_STEPS <= len(plan.steps) <= MAX_STEPS:
        raise ValueError(f"{len(plan.steps)} steps")


def plan_task(who: str, task: str, priority: str) -> tuple[Plan, Impact, list[AgentEvent]]:
    prompt = PLANNER_PROMPT.format(min=MIN_STEPS, max=MAX_STEPS, who=who, task=task, priority=priority)
    plan, spent = call_json(prompt, Plan, _check_plan)
    log = [AgentEvent(agent="planner", message=f"Split the request into {len(plan.steps)} steps: "
                      + "; ".join(f"{i + 1}. {s.title}" for i, s in enumerate(plan.steps)))]
    return plan, spent, log


# ---------- Reviewer ----------

class LabelChange(BaseModel):
    step_index: int
    field: Literal["task_type", "output_length", "need_level", "input_size"]
    new_value: str
    reason: str


class Review(BaseModel):
    ok: bool
    changes: list[LabelChange]


REVIEW_ROUNDS = 2
REVIEWER_PROMPT = """You review an AI work plan for a user. Re-read their request and check each step's labels.
Change a label only if the request clearly calls for it (e.g. "for an exam" means mistakes hurt:
raise need_level). Never lower quality below what the user asked for. If the plan is fine, answer ok=true.
Allowed values: task_type code|math|long_documents|instructions|agent_tools|general;
output_length short|medium|long; need_level basic|standard|high; input_size small|large.

User profile: {who}
User request: {task}
Plan (index: title — labels — chosen model, score / threshold on its benchmark):
{rows}
"""


def _apply(change: LabelChange, steps: list[StepResult], priority: str, log: list[AgentEvent]) -> bool:
    if not 0 <= change.step_index < len(steps):
        return False
    old = steps[change.step_index]
    try:
        labels = StepLabels(**{**old.labels.model_dump(), change.field: change.new_value})
    except ValidationError:
        return False
    if labels == old.labels:
        return False
    planned = PlannedStep(title=old.title, why=old.why, say_less_prompt=old.say_less_prompt, labels=labels, tool=old.tool)
    new = build_step(planned, priority)
    steps[change.step_index] = new
    log.append(AgentEvent(agent="reviewer", message=f"Step {change.step_index + 1} ({old.title}): "
                          f"{change.field} {getattr(old.labels, change.field)} → {change.new_value}. {change.reason}"))
    delta = compare(labels, old.choice.model, new.choice.model)
    score = "" if delta["score_delta"] is None else f", {delta['score_delta']:+} points on {delta['benchmark']}"
    log.append(AgentEvent(agent="engine", message=f"Step {change.step_index + 1}: {old.choice.model} → "
                          f"{new.choice.model}: {delta['energy_delta_wh']:+.2f} Wh{score}"))
    return True


def review_plan(who: str, task: str, steps: list[StepResult], priority: str) -> tuple[list[StepResult], Impact, list[AgentEvent]]:
    steps, spent, log = list(steps), [], []
    for _ in range(REVIEW_ROUNDS):
        rows = "\n".join(
            f"{i}: {s.title} — {s.labels.model_dump()} — {s.choice.model}, {s.choice.score} / {s.choice.threshold}"
            for i, s in enumerate(steps))
        try:
            review, cost = call_json(REVIEWER_PROMPT.format(who=who, task=task, rows=rows), Review)
        except PlanningError:
            log.append(AgentEvent(agent="reviewer", message="Couldn't review this plan; keeping it as is."))
            break
        spent.append(cost)
        applied = [c for c in review.changes if _apply(c, steps, priority, log)]
        if review.ok or not applied:
            if not applied:
                log.append(AgentEvent(agent="reviewer", message="Plan OK."))
            break
    return steps, total(spent), log


# ---------- Assistant ----------

class AssistantReply(BaseModel):
    reply: str
    priority: Literal["balanced", "energy", "carbon", "water"] | None
    changes: list[LabelChange]


ASSISTANT_PROMPT = """You help a user adjust their AI work plan. Answer briefly and in their language.
You can: change a step's labels (changes), or change what the plan optimises (priority: balanced, energy,
carbon or water). Never invent numbers: the app recomputes them. Never lower quality below what the user asked.
Allowed label values: task_type code|math|long_documents|instructions|agent_tools|general;
output_length short|medium|long; need_level basic|standard|high; input_size small|large.

Current priority: {priority}
Plan (index: title — labels — model):
{rows}

User: {message}
"""


def assist(message: str, steps: list[StepResult], priority: str) -> tuple[str, list[StepResult], list[AgentEvent], str]:
    rows = "\n".join(f"{i}: {s.title} — {s.labels.model_dump()} — {s.choice.model}" for i, s in enumerate(steps))
    answer, _ = call_json(ASSISTANT_PROMPT.format(priority=priority, rows=rows, message=message), AssistantReply)
    steps, log = list(steps), [AgentEvent(agent="assistant", message=answer.reply)]
    if answer.priority and answer.priority != priority:
        priority = answer.priority
        steps = [build_step(PlannedStep(title=s.title, why=s.why, say_less_prompt=s.say_less_prompt, labels=s.labels, tool=s.tool), priority)
                 for s in steps]
        log.append(AgentEvent(agent="engine", message=f"Re-optimised every step for {priority}."))
    for change in answer.changes:
        _apply(change, steps, priority, log)
    return answer.reply, steps, log, priority
