"""FastAPI app: the HTTP contract in AGENTS.md. Serves the built React app from app/dist too."""
from __future__ import annotations

import asyncio
import json
import queue
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from mindshift.agents import PlanningError, assist, plan_task, review_plan
from mindshift.catalog import LENGTHS, load_catalog
from mindshift.data import REPO_ROOT
from mindshift.engine import add, build_step, evaluate_workflow, step_model
from mindshift.react_agent import chat_with_agent, plan_with_agent
from mindshift.schemas import AgentEvent, Impact, PlannedStep, Priority, StepLabels, StepResult

PLAN_ERROR = "Couldn't plan that — add a bit more detail"

def warm_cache(days: int = 120) -> None:
    """Load the dataset and build recent per-date catalogs, so the first Wrapped is fast."""
    from mindshift.catalog import snapshot_dates
    load_catalog()
    for day in snapshot_dates()[-days:]:
        load_catalog(str(day)[:10])


@asynccontextmanager
async def lifespan(_app):
    load_catalog()  # load the dataset once, before any request or the warm-up thread
    threading.Thread(target=warm_cache, daemon=True).start()
    yield


app = FastAPI(title="GreenFlow", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])


class PlanRequest(BaseModel):
    who: str
    task: str
    priority: Priority = "balanced"


class EvalStep(BaseModel):
    labels: StepLabels
    model: str | None = None  # None: the step is done by a plain tool, no AI


class EvaluateRequest(BaseModel):
    steps: list[EvalStep]
    priority: Priority = "balanced"
    scale: float = Field(1, gt=0)


def plan_response(steps: list[StepResult], priority: str, planning: Impact, log: list) -> dict:
    result = evaluate_workflow([(s.labels, step_model(s)) for s in steps], priority)
    best = result["baselines"][0].impact.energy_wh
    gain = best - result["totals"].energy_wh
    return {
        "steps": steps,
        "totals": result["totals"],
        "baselines": result["baselines"],
        "planning_footprint": planning,
        "break_even_runs": round(planning.energy_wh / gain, 2) if gain > 0 else None,
        "agent_log": log,
    }


def one_shot_plan(who: str, task: str, priority: str) -> tuple[list[StepResult], Impact, list]:
    """The pre-agent pipeline: one Planner call, then the Reviewer. The agent's fallback."""
    planned, spent, log = plan_task(who, task, priority)
    steps = [build_step(s, priority) for s in planned.steps]
    if review_plan is not None:
        steps, review_spent, review_log = review_plan(who, task, steps, priority)
        spent, log = add(spent, review_spent), log + review_log
    return steps, spent, log


@app.post("/api/plan")
def plan(req: PlanRequest) -> dict:
    """The ReAct planning agent; if it fails, the one-shot Planner, so a plan always comes back."""
    try:
        steps, spent, log = plan_with_agent(req.who, req.task, req.priority)
    except PlanningError as agent_error:
        try:
            steps, spent, log = one_shot_plan(req.who, req.task, req.priority)
        except PlanningError:
            raise HTTPException(status_code=422, detail=PLAN_ERROR)
        spent = add(agent_error.spent, spent)
        log = [AgentEvent(agent="planner", message="The agent couldn't finish; the one-shot planner took over.")] + log
    return plan_response(steps, req.priority, spent, log)


@app.post("/api/evaluate")
def evaluate(req: EvaluateRequest) -> dict:
    try:
        return evaluate_workflow([(s.labels, s.model) for s in req.steps], req.priority, req.scale)
    except KeyError as e:
        raise HTTPException(status_code=422, detail=f"Unknown model: {e.args[0]}")


class RebuildRequest(BaseModel):
    steps: list[PlannedStep]
    priority: Priority = "balanced"


@app.post("/api/rebuild")
def rebuild(req: RebuildRequest) -> dict:
    """Re-pick every step's model for a new priority. Engine only, no AI call."""
    return {"steps": [build_step(s, req.priority) for s in req.steps]}


class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    text: str


class AssistantRequest(BaseModel):
    message: str
    steps: list[StepResult]
    priority: Priority = "balanced"
    conversation: list[ChatMessage] = []  # earlier messages, oldest first


@app.post("/api/assistant")
def assistant(req: AssistantRequest) -> dict:
    """The chat assistant (a ReAct agent over the engine); if it fails, the one-shot Assistant."""
    cost = Impact()
    try:
        reply, steps, log, priority, cost = chat_with_agent(
            req.message, req.steps, req.priority, [m.model_dump() for m in req.conversation])
    except PlanningError as agent_error:
        try:
            reply, steps, log, priority = assist(req.message, req.steps, req.priority)
        except PlanningError:
            raise HTTPException(status_code=422, detail="Sorry, I didn't get that. Can you rephrase?")
        except KeyError as e:
            raise HTTPException(status_code=422, detail=f"Unknown model: {e.args[0]}")
        cost = agent_error.spent
    result = evaluate_workflow([(s.labels, step_model(s)) for s in steps], priority)
    return {"reply": reply, "priority": priority, "steps": steps, "totals": result["totals"],
            "baselines": result["baselines"], "agent_log": log, "cost": cost}


@app.get("/api/models")
def models(length: str = "medium") -> list[dict]:
    cat = load_catalog()
    rows = cat[cat["length"] == LENGTHS.get(length, "Medium")].sort_values("Model")
    return [{"model": r.Model, "host": r.Host} for r in rows.itertuples()]


@app.post("/api/wrapped")
async def wrapped_endpoint(file: UploadFile = File(...), consent: bool = Form(False)) -> dict:
    from mindshift.wrapped import build_wrapped
    try:
        data = json.loads(await file.read())
        if not isinstance(data, list):
            raise ValueError
    except ValueError:
        raise HTTPException(status_code=400, detail="This doesn't look like a conversations.json export")
    try:
        return build_wrapped(data, consent)
    except (KeyError, TypeError, AttributeError, ValueError):
        raise HTTPException(status_code=400, detail="This doesn't look like a conversations.json export")
    except PlanningError:
        raise HTTPException(status_code=422, detail="Couldn't classify the conversations, try again")


@app.post("/api/wrapped/stream")
async def wrapped_stream(file: UploadFile = File(...), consent: bool = Form(False)) -> StreamingResponse:
    """Same as /api/wrapped, as NDJSON lines: {"type": "event", agent, message} while the agents work,
    then {"type": "result", data} or {"type": "error", detail}. The live screen shows each step."""
    from mindshift.wrapped import build_wrapped
    raw = await file.read()
    lines: queue.Queue = queue.Queue()
    bad = "This doesn't look like a conversations.json export"

    def work():
        try:
            data = json.loads(raw)
            if not isinstance(data, list):
                raise ValueError
            result = build_wrapped(data, consent, on_event=lambda e: lines.put({"type": "event", **e.model_dump()}))
            lines.put({"type": "result", "data": jsonable_encoder(result)})
        except PlanningError:
            lines.put({"type": "error", "detail": "Couldn't classify the conversations, try again"})
        except (KeyError, TypeError, AttributeError, ValueError):
            lines.put({"type": "error", "detail": bad})
        except Exception:  # never leave the stream hanging
            lines.put({"type": "error", "detail": "Something went wrong while reading the export."})
        lines.put(None)

    threading.Thread(target=work, daemon=True).start()

    async def stream():
        while (line := await asyncio.to_thread(lines.get)) is not None:
            yield json.dumps(line) + "\n"
    return StreamingResponse(stream(), media_type="application/x-ndjson")


_dist = REPO_ROOT / "app" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="app")
