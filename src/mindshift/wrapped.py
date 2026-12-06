"""AI Wrapped: price a real chat export with the dataset, and what it could have cost.

Baseline = what the user actually did. "Same quality" = the need level the agents detect for
each conversation (the Planner's rule), not the quality of the model the user happened to use.
"""
from __future__ import annotations

import functools
import math

import pandas as pd
from pydantic import BaseModel

from mindshift import agents, analyst
from mindshift.catalog import dataset, load_catalog, snapshot_dates
from mindshift.engine import LENGTHS, find_models, impact_for_tokens, total
from mindshift.schemas import AgentEvent, Impact, StepLabels

DATE_MIN, DATE_MAX = pd.Timestamp("2025-09-10"), pd.Timestamp("2026-11-18")
DEFAULT_MODEL = "Claude 4.5 Sonnet"  # Claude exports don't record the model
CLAUDE_FAMILY = {"opus": "Claude 4.1 Opus", "haiku": "Claude 4.5 Haiku", "sonnet": "Claude 4.5 Sonnet"}
LENGTH_TOKENS = {"short": 300, "medium": 1000, "long": 1500}
PHONE_CHARGE_WH = 15.0  # assumption, declared in the README
BATCH = 50


# ---------- Parsing ----------

def _map_model(name: str | None, known: set[str]) -> tuple[str | None, bool]:
    """(dataset model, estimated). None model = skipped."""
    if not name:
        return DEFAULT_MODEL, True
    if name in known:
        return name, False
    low = name.lower()
    if "claude" in low:
        family = next((f for f in CLAUDE_FAMILY if f in low), "sonnet")
        return CLAUDE_FAMILY[family], True
    return None, False


def _nearest_snapshot(day: pd.Timestamp) -> pd.Timestamp:
    dates = snapshot_dates()
    return min(dates, key=lambda d: abs(pd.Timestamp(d) - day))


def parse_export(data: list[dict]) -> list[dict]:
    known = set(load_catalog()["Model"])
    out = []
    for c in data:
        day = pd.Timestamp(c["created_at"][:10])
        day = min(max(day, DATE_MIN), DATE_MAX)
        first = next((m["text"] for m in c.get("chat_messages", []) if m.get("sender") == "human"), "")
        replies = []
        for m in c.get("chat_messages", []):
            if m.get("sender") != "assistant":
                continue
            model, estimated = _map_model(m.get("model"), known)
            replies.append({"tokens": math.ceil(len(m.get("text") or "") / 4), "model": model,
                            "estimated": estimated, "skipped": model is None})
        out.append({"id": c.get("uuid"), "title": c.get("name") or "(untitled)", "date": day.date(),
                    "first_prompt": first[:200], "synthetic": bool(c.get("synthetic")), "replies": replies})
    return out


# ---------- Footprints ----------

def _dated_catalog(day):
    return load_catalog(str(_nearest_snapshot(pd.Timestamp(day)).date()))


@functools.lru_cache(maxsize=None)
def _dates_with(length: str) -> tuple:
    """Snapshot dates that have rows at this length ('Short'...). Short and Medium miss many dates."""
    df = dataset()
    return tuple(sorted(df.loc[df["length"].astype(str) == length, "date"].unique()))


def _smart_catalog(day, output_length: str):
    """The nearest snapshot that has the answer length the conversation needed."""
    day = pd.Timestamp(day)
    dates = _dates_with(LENGTHS[output_length]) or tuple(snapshot_dates())
    return load_catalog(str(pd.Timestamp(min(dates, key=lambda d: abs(pd.Timestamp(d) - day))).date()))


def _smart_for(conv: dict, lab: StepLabels) -> tuple[Impact, str]:
    """The conversation redone with the lightest model above the bar, answers no longer than needed."""
    cat = _smart_catalog(conv["date"], lab.output_length)
    best = find_models(lab, "energy", cat=cat)[0].model  # saving is measured in energy
    cap = LENGTH_TOKENS[lab.output_length]
    return total(impact_for_tokens(best, min(r["tokens"], cap), cat) for r in conv["replies"] if not r["skipped"]), best


def _actual(reply: dict, day) -> Impact:
    cat = _dated_catalog(day)
    if reply["model"] not in set(cat["Model"]):
        cat = load_catalog()
    return impact_for_tokens(reply["model"], reply["tokens"], cat)


class _Labels(BaseModel):
    items: list[StepLabels]


LABEL_PROMPT = """Label each conversation below with what it really needed.
Use ONLY: task_type code|math|long_documents|instructions|agent_tools|general;
output_length short|medium|long; need_level basic|standard|high; input_size small|large.
Return exactly one label object per conversation, in the same order.

{rows}
"""


def label_conversations(convs: list[dict], emit=None) -> tuple[list[StepLabels], Impact]:
    labels, spent = [], []
    for start in range(0, len(convs), BATCH):
        batch = convs[start:start + BATCH]
        rows = "\n".join(f"{i + 1}. [{c['title']}] {c['first_prompt']}" for i, c in enumerate(batch))

        def check(obj, n=len(batch)):
            if len(obj.items) != n:
                raise ValueError("wrong count")
        obj, cost = agents.call_json(LABEL_PROMPT.format(rows=rows), _Labels, check)
        labels += obj.items
        spent.append(cost)
        if emit:
            emit("labeller", f"Read conversations {start + 1}–{start + len(batch)}: what each one really needed.")
    return labels, total(spent)


# ---------- Cards ----------

def build_wrapped(data: list[dict], consent: bool, on_event=None) -> dict:
    """The Wrapped cards. ``on_event(AgentEvent)`` gets every step as it happens (the live screen)."""
    log: list[AgentEvent] = []

    def emit(agent, message):
        event = AgentEvent(agent=agent, message=message)
        log.append(event)
        if on_event:
            on_event(event)

    convs = parse_export(data)
    n_replies = sum(len(c["replies"]) for c in convs)
    emit("engine", f"Opened your export: {len(convs)} conversations, {n_replies} answers.")
    per_conv = []
    step = max(10, len(convs) // 5)  # a progress line every ~20%: loading old snapshots takes a while
    for k, c in enumerate(convs, 1):
        used = [r for r in c["replies"] if not r["skipped"]]
        per_conv.append(total(_actual(r, c["date"]) for r in used))
        if k % step == 0 and k < len(convs):
            emit("engine", f"Priced {k} of {len(convs)} conversations, each on the snapshot of its own day ({c['date']}).")
    actual = total(per_conv)
    emit("engine", f"Priced every answer on the dataset snapshot of its own day: {actual.energy_wh:.0f} Wh in all.")
    priciest = max(range(len(convs)), key=lambda i: per_conv[i].energy_wh) if convs else None
    replies = [r for c in convs for r in c["replies"] if not r["skipped"]]
    long_share = 100 * sum(r["tokens"] > LENGTH_TOKENS["medium"] for r in replies) / max(len(replies), 1)

    smart, saveable, habits, labelling = None, None, [], Impact()
    findings, next_time, analysis = [], None, Impact()
    overkill = 0.0
    novelist = long_share
    if consent and convs:
        emit("labeller", f"Reading the {len(convs)} conversations, {BATCH} at a time…")
        labels, labelling = label_conversations(convs, emit=emit)

        def reprice(i, lab):
            return _smart_for(convs[i], lab)
        priced = [reprice(i, lab) for i, lab in enumerate(labels)]
        ws = analyst.Workspace(convs=convs, actual=per_conv, labels=list(labels),
                               smart=[p[0] for p in priced], models=[p[1] for p in priced], reprice=reprice,
                               on_event=on_event)
        findings, next_time = analyst.investigate(ws)  # may relabel: totals below use its labels
        log += ws.log
        analysis = analyst.footprint(ws)
        labels = ws.labels

        smart = total(ws.smart)
        too_long, basic_total, basic_opus = 0, 0, 0
        for c, lab in zip(convs, labels):
            cap = LENGTH_TOKENS[lab.output_length]
            too_long += sum(r["tokens"] > cap for r in c["replies"] if not r["skipped"])
            if lab.need_level == "basic":
                basic_total += 1
                basic_opus += any("Opus" in (r["model"] or "") for r in c["replies"])
        saveable = round(100 * (1 - smart.energy_wh / actual.energy_wh), 1) if actual.energy_wh else 0.0
        saveable = max(0.0, saveable)
        overkill = 100 * basic_opus / max(basic_total, 1)
        novelist = 100 * too_long / max(len(replies), 1)
        habits.append(f"{overkill:.0f}% of your simple requests went to Opus, the heaviest Claude model")
        habits.append(f"{novelist:.0f}% of the answers were longer than the task needed")
    else:
        habits.append(f"{long_share:.0f}% of the answers were over 1,000 tokens")

    profile = "The Overkiller" if overkill >= 30 else "The Novelist" if novelist >= 40 else "The Sober User"
    return {
        "cards": {
            "total": actual,
            "equivalents": {"phone_charges": round(actual.energy_wh / PHONE_CHARGE_WH, 1)},
            "most_expensive": None if priciest is None else {"title": convs[priciest]["title"], "impact": per_conv[priciest]},
            "habits": habits,
            "profile": profile,
            "saveable_pct": saveable,
            "findings": findings,
            "next_time": next_time,
        },
        "actual": actual,
        "smart": smart,
        "labelling_footprint": total([labelling, analysis]),
        "agent_log": log,
        "counts": {
            "conversations": len(convs),
            "synthetic": sum(c["synthetic"] for c in convs),
            "estimated": sum(any(r["estimated"] for r in c["replies"]) for c in convs),
            "skipped": sum(any(r["skipped"] for r in c["replies"]) for c in convs),
        },
    }
