import pytest

from mindshift.data import FULL_CSV

pytestmark = pytest.mark.skipif(not FULL_CSV.exists(), reason="needs the full dataset")

from fastapi.testclient import TestClient  # noqa: E402

from mindshift import agents, api  # noqa: E402
from mindshift.schemas import AgentEvent, Impact, Plan  # noqa: E402

PLAN = Plan.model_validate({"steps": [
    {"title": "Find the bug", "why": "x", "say_less_prompt": "Think briefly.",
     "labels": {"task_type": "code", "output_length": "medium", "need_level": "high", "input_size": "small"}},
    {"title": "Write a test", "why": "x", "say_less_prompt": "Code only.",
     "labels": {"task_type": "code", "output_length": "short", "need_level": "standard", "input_size": "small"}},
]})


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api, "plan_task", lambda who, task, priority: (
        PLAN, Impact(energy_wh=1.6), [AgentEvent(agent="planner", message="2 steps")]))
    monkeypatch.setattr(api, "review_plan", None, raising=False)

    def agent_fails(*a):  # these tests cover the one-shot planner; the agent has its own tests
        raise agents.PlanningError("agent off")
    monkeypatch.setattr(api, "plan_with_agent", agent_fails)
    monkeypatch.setattr(api, "chat_with_agent", agent_fails)  # never reach Gemini from tests
    return TestClient(api.app)


def test_plan_ok(client):
    r = client.post("/api/plan", json={"who": "Developer", "task": "fix a race", "priority": "energy"})
    assert r.status_code == 200
    body = r.json()
    assert len(body["baselines"]) == 3 and len(body["steps"]) == 2
    assert body["steps"][0]["choice"]["meets_need"] is True
    assert body["planning_footprint"]["energy_wh"] == 1.6


def test_plan_invalid_422(client, monkeypatch):
    def boom(*a):
        raise agents.PlanningError("bad")
    monkeypatch.setattr(api, "plan_task", boom)
    r = client.post("/api/plan", json={"who": "x", "task": "y", "priority": "energy"})
    assert r.status_code == 422
    assert r.json()["detail"] == "Couldn't plan that — add a bit more detail"


def test_evaluate_below_need_flag(client):
    labels = PLAN.steps[0].labels.model_dump()
    r = client.post("/api/evaluate", json={"steps": [{"labels": labels, "model": "Llama 3.1 8B"}], "priority": "energy", "scale": 52})
    assert r.status_code == 200
    assert r.json()["per_step"][0]["meets_need"] is False
    assert r.json()["totals"]["energy_wh"] > 0


def test_evaluate_calls_no_llm(client, monkeypatch):
    def no_llm(*a, **k):
        raise AssertionError("LLM called")
    monkeypatch.setattr(agents, "_generate", no_llm)
    labels = PLAN.steps[0].labels.model_dump()
    r = client.post("/api/evaluate", json={"steps": [{"labels": labels, "model": "GPT-5 (high)"}], "priority": "energy", "scale": 1})
    assert r.status_code == 200


def test_models_list(client):
    r = client.get("/api/models", params={"length": "medium"})
    assert r.status_code == 200 and any(m["model"] == "GPT-5 (high)" for m in r.json())


def test_wrapped_endpoint_without_consent(client):
    import json
    export = [{"uuid": "c", "name": "Typo", "created_at": "2026-11-09T10:00:00Z", "chat_messages": [
        {"sender": "human", "text": "fix typo"}, {"sender": "assistant", "text": "x" * 800}]}]
    r = client.post("/api/wrapped", files={"file": ("conversations.json", json.dumps(export), "application/json")},
                    data={"consent": "false"})
    assert r.status_code == 200
    assert r.json()["counts"]["conversations"] == 1 and r.json()["cards"]["saveable_pct"] is None


def test_wrapped_rejects_bad_file(client):
    r = client.post("/api/wrapped", files={"file": ("x.json", "not json", "application/json")}, data={"consent": "false"})
    assert r.status_code == 400


def test_warm_cache_builds_recent_catalogs():
    from mindshift.catalog import _cached
    _cached.cache_clear()
    api.warm_cache(days=3)
    assert _cached.cache_info().currsize >= 4  # latest + 3 recent dates


def test_assistant_endpoint(client, monkeypatch):
    from mindshift.engine import build_step
    steps = [build_step(s, "energy") for s in PLAN.steps]
    monkeypatch.setattr(api, "assist", lambda message, steps, priority: ("Done.", steps, [AgentEvent(agent="assistant", message="Done.")], "water"))
    r = client.post("/api/assistant", json={"message": "save water", "steps": [s.model_dump() for s in steps], "priority": "energy"})
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == "Done." and body["priority"] == "water" and len(body["baselines"]) == 3


def test_assistant_endpoint_error_is_422(client, monkeypatch):
    from mindshift.engine import build_step
    def boom(*a):
        raise agents.PlanningError("x")
    monkeypatch.setattr(api, "assist", boom)
    steps = [build_step(s, "energy") for s in PLAN.steps]
    r = client.post("/api/assistant", json={"message": "?", "steps": [s.model_dump() for s in steps], "priority": "energy"})
    assert r.status_code == 422


def test_wrapped_chatgpt_shape_is_400(client):
    import json
    export = [{"title": "x", "create_time": 1.7e9, "mapping": {}}]
    r = client.post("/api/wrapped", files={"file": ("c.json", json.dumps(export), "application/json")}, data={"consent": "false"})
    assert r.status_code == 400


def test_evaluate_unknown_model_is_422(client):
    labels = PLAN.steps[0].labels.model_dump()
    r = client.post("/api/evaluate", json={"steps": [{"labels": labels, "model": "Nope"}], "priority": "energy", "scale": 1})
    assert r.status_code == 422 and "Nope" in r.json()["detail"]


def test_evaluate_rejects_non_positive_scale(client):
    labels = PLAN.steps[0].labels.model_dump()
    r = client.post("/api/evaluate", json={"steps": [{"labels": labels, "model": "GPT-5 (high)"}], "priority": "energy", "scale": 0})
    assert r.status_code == 422


def test_rebuild_repicks_for_priority(client):
    from mindshift.engine import find_models
    body = {"steps": [s.model_dump() for s in PLAN.steps], "priority": "water"}
    r = client.post("/api/rebuild", json=body)
    assert r.status_code == 200
    steps = r.json()["steps"]
    assert [s["choice"]["model"] for s in steps] == [find_models(s.labels, "water")[0].model for s in PLAN.steps]


def test_plan_default_priority_is_balanced(client, monkeypatch):
    seen = []
    monkeypatch.setattr(api, "plan_task", lambda who, task, priority: (
        seen.append(priority) or PLAN, Impact(energy_wh=1.6), [AgentEvent(agent="planner", message="2 steps")]))
    r = client.post("/api/plan", json={"who": "Developer", "task": "fix a race"})
    assert r.status_code == 200 and seen == ["balanced"]


def test_plan_uses_the_agent_and_its_function_steps(client, monkeypatch):
    from mindshift.engine import build_step
    from mindshift.schemas import ToolUse
    steps = [build_step(s, "balanced") for s in PLAN.steps]
    steps[1] = steps[1].model_copy(update={"tool": ToolUse(name="Python", how="sorted(x)")})
    log = [AgentEvent(agent="planner", kind="thought", message="sorting is code")]
    monkeypatch.setattr(api, "plan_with_agent", lambda who, task, priority: (steps, Impact(energy_wh=2.0), log))
    body = client.post("/api/plan", json={"who": "Dev", "task": "fix and sort", "priority": "balanced"}).json()
    assert body["steps"][1]["tool"] == {"name": "Python", "how": "sorted(x)"}
    assert body["agent_log"][0]["kind"] == "thought"
    assert body["totals"]["energy_wh"] == pytest.approx(steps[0].choice.impact.energy_wh)


def test_plan_falls_back_to_one_shot_and_counts_agent_cost(client, monkeypatch):
    def agent_fails(*a):
        raise agents.PlanningError("loop broke", Impact(energy_wh=0.5))
    monkeypatch.setattr(api, "plan_with_agent", agent_fails)
    body = client.post("/api/plan", json={"who": "Dev", "task": "fix", "priority": "energy"}).json()
    assert len(body["steps"]) == 2
    assert body["planning_footprint"]["energy_wh"] == pytest.approx(2.1)
    assert "one-shot planner" in body["agent_log"][0]["message"]


def test_evaluate_accepts_function_steps(client):
    labels = PLAN.steps[0].labels.model_dump()
    r = client.post("/api/evaluate", json={"steps": [{"labels": labels, "model": None}, {"labels": labels, "model": "GPT-5 (high)"}]})
    assert r.status_code == 200
    per = r.json()["per_step"]
    assert per[0]["model"] == "No AI" and per[0]["impact"]["energy_wh"] == 0
    assert per[1]["impact"]["energy_wh"] > 0


def test_rebuild_keeps_function_steps(client):
    step = PLAN.steps[0].model_dump() | {"tool": {"name": "Calculator", "how": "x*2"}}
    r = client.post("/api/rebuild", json={"steps": [step], "priority": "water"})
    assert r.json()["steps"][0]["tool"]["how"] == "x*2"


def test_assistant_uses_the_chat_agent(client, monkeypatch):
    from mindshift.engine import build_step
    steps = [build_step(s, "energy") for s in PLAN.steps]
    seen = {}

    def chat(message, steps, priority, conversation):
        seen["conversation"] = conversation
        log = [AgentEvent(agent="assistant", kind="action", message="explain_step: step 1")]
        return "Because it scores best.", steps, log, priority, Impact(energy_wh=3.6)
    monkeypatch.setattr(api, "chat_with_agent", chat)
    r = client.post("/api/assistant", json={"message": "why?", "steps": [s.model_dump() for s in steps], "priority": "energy",
                                            "conversation": [{"role": "user", "text": "hi"}]})
    body = r.json()
    assert body["reply"] == "Because it scores best." and body["cost"]["energy_wh"] == 3.6
    assert body["agent_log"][0]["kind"] == "action" and seen["conversation"] == [{"role": "user", "text": "hi"}]

def test_wrapped_stream_sends_events_then_the_result(client, monkeypatch):
    import json
    from mindshift import wrapped
    from mindshift.schemas import StepLabels
    lab = StepLabels(task_type="general", output_length="short", need_level="basic", input_size="small")
    monkeypatch.setattr(wrapped, "label_conversations", lambda convs, emit=None: ([lab] * len(convs), wrapped.Impact()))
    monkeypatch.setattr(wrapped.analyst, "investigate", lambda ws: (ws.emit("analyst", "Looking at your heaviest chats."), ([], None))[1])
    export = [{"uuid": "c", "name": "Typo", "created_at": "2026-11-09T10:00:00Z", "chat_messages": [
        {"sender": "human", "text": "fix typo"}, {"sender": "assistant", "text": "x" * 800}]}]
    r = client.post("/api/wrapped/stream", files={"file": ("conversations.json", json.dumps(export), "application/json")},
                    data={"consent": "true"})
    lines = [json.loads(x) for x in r.text.splitlines() if x]
    assert r.status_code == 200
    assert [x["type"] for x in lines][-1] == "result"
    events = [x for x in lines if x["type"] == "event"]
    assert any(e["agent"] == "engine" for e in events) and any(e["agent"] == "analyst" for e in events)
    assert lines[-1]["data"]["counts"]["conversations"] == 1


def test_wrapped_stream_bad_file_is_an_error_line(client):
    import json
    r = client.post("/api/wrapped/stream", files={"file": ("x.json", "not json", "application/json")}, data={"consent": "false"})
    last = json.loads(r.text.splitlines()[-1])
    assert last["type"] == "error" and "conversations.json" in last["detail"]
