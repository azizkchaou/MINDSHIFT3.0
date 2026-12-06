"""The Analyst: an agent that investigates a chat history with engine tools (AI Wrapped, Revision 4).

Each turn the agent returns ONE action as JSON; the engine runs it and sends back the result, tagged r1, r2…
The agent reads the numbers but may only cite them through placeholders ({r2.saved_pct}); code fills them in.
AI understands, code calculates.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Literal

from pydantic import BaseModel, ValidationError

from mindshift import agents
from mindshift.engine import total
from mindshift.schemas import AgentEvent, Impact, Length, Need, StepLabels

MAX_STEPS = 8
MAX_FINDINGS = 3


class Finding(BaseModel):
    headline: str
    detail: str


class NextTime(BaseModel):
    conversation_id: int
    say_less_prompt: str
    labels: StepLabels


class Action(BaseModel):
    thought: str
    tool: Literal["top_conversations", "read_conversation", "relabel", "pattern", "finish"]
    by: Literal["energy", "carbon", "water"] | None = None
    n: int | None = None
    conversation_id: int | None = None
    labels: StepLabels | None = None
    reason: str | None = None
    model_contains: str | None = None
    need_level: Need | None = None
    length: Length | None = None
    findings: list[Finding] | None = None
    next_time: NextTime | None = None


@dataclass
class Workspace:
    """What the tools work on. `reprice(i, labels)` → (smart impact of conversation i, model picked)."""
    convs: list[dict]
    actual: list[Impact]
    labels: list[StepLabels]
    smart: list[Impact]
    models: list[str]
    reprice: Callable[[int, StepLabels], tuple[Impact, str]]
    results: dict[str, dict] = field(default_factory=dict)
    log: list[AgentEvent] = field(default_factory=list)
    spent: list[Impact] = field(default_factory=list)
    on_event: Callable[[AgentEvent], None] | None = None  # live stream to the app

    def emit(self, agent: str, message: str) -> None:
        event = AgentEvent(agent=agent, message=message)
        self.log.append(event)
        if self.on_event:
            self.on_event(event)


# ---------- tools (pure engine; every number is computed here)

def _saved(actual: float, smart: float) -> float:
    return round(max(0.0, 100 * (1 - smart / actual)), 1) if actual else 0.0


def _used_model(c: dict) -> str:
    models = sorted({r["model"] for r in c["replies"] if r["model"]})
    return ", ".join(models) or "unknown"


def _summary(ws: Workspace, i: int) -> dict:
    c, a, s = ws.convs[i], ws.actual[i], ws.smart[i]
    return {"id": i, "title": c["title"], "model": _used_model(c),
            "tokens": sum(r["tokens"] for r in c["replies"] if not r["skipped"]),
            "labels": ws.labels[i].model_dump(), "energy_wh": round(a.energy_wh, 2),
            "share_pct": round(100 * a.energy_wh / max(sum(x.energy_wh for x in ws.actual), 1e-9), 1),
            "lighter_model": ws.models[i], "saved_pct": _saved(a.energy_wh, s.energy_wh)}


KEY = {"energy": "energy_wh", "carbon": "carbon_g", "water": "water_ml"}


def top_conversations(ws: Workspace, by: str | None, n: int | None) -> dict:
    key = KEY.get(by or "energy", "energy_wh")
    order = sorted(range(len(ws.convs)), key=lambda i: getattr(ws.actual[i], key), reverse=True)
    top = [_summary(ws, i) for i in order[:max(1, min(n or 5, 8))]]
    return {"conversations": top, "top_share_pct": round(sum(t["share_pct"] for t in top), 1)}


def read_conversation(ws: Workspace, i: int) -> dict:
    return {**_summary(ws, i), "first_message": ws.convs[i]["first_prompt"]}


def relabel(ws: Workspace, i: int, labels: StepLabels) -> dict:
    old_model, old = ws.models[i], ws.smart[i]
    ws.labels[i] = labels
    ws.smart[i], ws.models[i] = ws.reprice(i, labels)
    return {**_summary(ws, i), "previous_lighter_model": old_model,
            "change_wh": round(ws.smart[i].energy_wh - old.energy_wh, 2)}


def pattern(ws: Workspace, model_contains: str | None, need_level: str | None, length: str | None) -> dict:
    hits = [i for i, c in enumerate(ws.convs)
            if (not model_contains or model_contains.lower() in _used_model(c).lower())
            and (not need_level or ws.labels[i].need_level == need_level)
            and (not length or ws.labels[i].output_length == length)]
    actual = sum(ws.actual[i].energy_wh for i in hits)
    smart = sum(ws.smart[i].energy_wh for i in hits)
    return {"count": len(hits), "of_total": len(ws.convs), "energy_wh": round(actual, 2),
            "share_pct": round(100 * actual / max(sum(x.energy_wh for x in ws.actual), 1e-9), 1),
            "saved_pct": _saved(actual, smart)}


# ---------- placeholders: the agent cites numbers, code writes them

PLACEHOLDER = re.compile(r"\{(r\d+)((?:\.[a-z_0-9]+)+)\}")
RAW_FIGURE = re.compile(r"\d[\d.,]*\s*(%|[kMm]?Wh|kg|g|mL|L|t)(?![A-Za-z])")


def has_raw_figure(text: str) -> bool:
    return bool(RAW_FIGURE.search(PLACEHOLDER.sub("", text)))


def _fmt(key: str, v) -> str:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if key.endswith("_pct"):
            return f"{v:.0f}%"
        if key.endswith("_wh"):
            return f"{v / 1000:.2g} kWh" if v >= 1000 else f"{v:.3g} Wh"
        return f"{v:g}"
    return str(v)


def fill(text: str, results: dict[str, dict]) -> str | None:
    """Replace {r2.key} with the stored value; None if a placeholder is unknown or a raw figure is left."""
    if has_raw_figure(text):
        return None
    missing = False

    def sub(m):
        nonlocal missing
        value, path = results.get(m.group(1)), m.group(2).strip(".").split(".")
        for part in path:  # {r1.conversations.0.saved_pct}
            if isinstance(value, list) and part.isdigit() and int(part) < len(value):
                value = value[int(part)]
            elif isinstance(value, dict):
                value = value.get(part)
            else:
                value = None
        if value is None or isinstance(value, (dict, list)):
            missing = True
            return ""
        return _fmt(path[-1], value)
    out = PLACEHOLDER.sub(sub, text)
    if missing or "{" in out or "}" in out:
        return None
    return re.sub(r"(\d\s?(k?Wh|%))\s*\2", r"\1", out)  # doubled unit after a placeholder


# ---------- the loop

PROMPT = """You are the Analyst of GreenFlow's AI Wrapped. You investigate one person's AI chat history to find
the 2 or 3 habits that cost the most energy, CO2 and water, and that they could change WITHOUT losing quality.

Each conversation has labels from the Labeller (task_type, output_length, need_level, input_size) and a
"lighter_model": the lowest-energy model within 3 points of the best on that task's benchmark. Its saving is
"saved_pct". If you read a conversation and its labels are wrong, fix them with relabel (never lower the
quality it truly needed).

Tools (answer with ONE action per turn, as JSON):
- top_conversations(by: energy|carbon|water, n ≤ 8)
- read_conversation(conversation_id)
- relabel(conversation_id, labels, reason)
- pattern(model_contains?, need_level?, length?)   e.g. model_contains="Opus", need_level="basic"
- finish(findings, next_time)
   findings: up to 3 {{headline, detail}}, plain words, second person ("you").
   next_time: pick ONE conversation you READ and rewrite its first message as a short "Say Less" prompt: the SAME
   request (same subject, same number of items), minus what is not needed (no introduction, a format limit,
   "think briefly, then answer" if it needs reasoning); give the labels that prompt needs.

How to work: look at the heaviest conversations, READ at least two of them to check their labels (relabel if
wrong), test one habit with pattern, then finish.

STRICT RULE ON NUMBERS: never write a number yourself. Cite results only with placeholders like {{r2.share_pct}},
{{r3.saved_pct}}, {{r1.count}}, {{r4.energy_wh}} (result id + key). Text with a written figure is thrown away.
Do not use quantity words either ("half", "most", "twice"): use a placeholder.
Name conversations by their title, never by their id number.
You have {left} actions left. Finish before you run out.

Overview: {overview}
{history}
Your next action:"""


def _overview(ws: Workspace) -> str:
    models: dict[str, int] = {}
    for c in ws.convs:
        models[_used_model(c)] = models.get(_used_model(c), 0) + 1
    needs = {k: sum(lab.need_level == k for lab in ws.labels) for k in ("basic", "standard", "high")}
    return (f"{len(ws.convs)} conversations, {sum(x.energy_wh for x in ws.actual):.1f} Wh in all, "
            f"{_saved(sum(x.energy_wh for x in ws.actual), sum(x.energy_wh for x in ws.smart))}% saveable as labelled; "
            f"models used: {models}; need levels: {needs}")


def _run_tool(ws: Workspace, a: Action) -> dict:
    n = len(ws.convs)
    if a.tool == "top_conversations":
        return top_conversations(ws, a.by, a.n)
    if a.conversation_id is None or not 0 <= a.conversation_id < n:
        return {"error": f"conversation_id must be 0..{n - 1}"}
    if a.tool == "read_conversation":
        return read_conversation(ws, a.conversation_id)
    if a.labels is None:
        return {"error": "relabel needs labels"}
    return relabel(ws, a.conversation_id, a.labels)


def _event(ws: Workspace, agent: str, message: str) -> None:
    ws.emit(agent, message)


def _engine_line(a: Action, r: dict) -> str:
    if "error" in r:
        return r["error"]
    if a.tool == "top_conversations":
        t = r["conversations"][0]
        return (f"Top {len(r['conversations'])} by {a.by or 'energy'}: “{t['title']}” leads "
                f"({t['share_pct']}% of your energy); the top {len(r['conversations'])} make {r['top_share_pct']}%.")
    if a.tool == "pattern":
        return f"{r['count']}/{r['of_total']} conversations match, {r['share_pct']}% of your energy; a lighter pick saves {r['saved_pct']}% on them."
    if a.tool == "relabel":
        return f"Relabelled “{r['title']}”: lighter pick {r['previous_lighter_model']} → {r['lighter_model']} ({r['change_wh']:+} Wh)."
    return f"“{r['title']}”: {r['model']}, {r['energy_wh']} Wh; {r['lighter_model']} would save {r['saved_pct']}%."


def investigate(ws: Workspace) -> tuple[list[dict], dict | None]:
    """Run the loop. Returns (findings, next_time); on any failure, ([], None) and the log says why."""
    history: list[str] = []
    for step in range(MAX_STEPS):
        prompt = PROMPT.format(overview=_overview(ws), history="\n".join(history), left=MAX_STEPS - step)
        try:
            a, cost = agents.call_json(prompt, Action)
        except agents.PlanningError:
            _event(ws, "analyst", "Couldn't finish the investigation; showing the standard cards.")
            return [], None
        ws.spent.append(cost)
        _event(ws, "analyst", a.thought)
        if a.tool == "finish":
            return _finish(ws, a)
        rid = f"r{len(ws.results) + 1}"
        r = (pattern(ws, a.model_contains, a.need_level, a.length) if a.tool == "pattern" else _run_tool(ws, a))
        if a.tool == "relabel" and "error" not in r and a.reason:
            _event(ws, "analyst", f"Relabel: {a.reason}")
        ws.results[rid] = r
        _event(ws, "engine", _engine_line(a, r))
        history.append(f"Action {step + 1}: {a.model_dump_json(exclude_none=True)}\n{rid} = {r}")
    _event(ws, "analyst", "Ran out of steps before finishing; showing the standard cards.")
    return [], None


def _finish(ws: Workspace, a: Action) -> tuple[list[dict], dict | None]:
    findings = []
    for f in (a.findings or [])[:MAX_FINDINGS]:
        head, detail = fill(f.headline, ws.results), fill(f.detail, ws.results)
        if head and detail:
            findings.append({"headline": head, "detail": detail})
        else:
            _event(ws, "engine", f"Dropped a finding with a figure the engine didn't compute: “{f.headline}”.")
    nt = None
    if a.next_time and 0 <= a.next_time.conversation_id < len(ws.convs) and not has_raw_figure(a.next_time.say_less_prompt):
        i = a.next_time.conversation_id
        try:
            smart, model = ws.reprice(i, a.next_time.labels)
        except (KeyError, ValidationError, IndexError):
            smart, model = None, None
        if model:
            nt = {"title": ws.convs[i]["title"], "original": ws.convs[i]["first_prompt"],
                  "say_less_prompt": a.next_time.say_less_prompt, "model": model,
                  "saved_pct": _saved(ws.actual[i].energy_wh, smart.energy_wh)}
            _event(ws, "engine", f"Next time, “{ws.convs[i]['title']}” on {model}: {nt['saved_pct']}% less energy.")
    return findings, nt


def footprint(ws: Workspace) -> Impact:
    return total(ws.spent)
