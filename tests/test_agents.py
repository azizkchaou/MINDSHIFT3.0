import pytest

from mindshift import agents
from mindshift.data import FULL_CSV
from mindshift.schemas import Plan

pytestmark = pytest.mark.skipif(not FULL_CSV.exists(), reason="needs the full dataset")

GOOD = {
    "steps": [
        {"title": "Extract findings", "why": "accuracy", "say_less_prompt": "List the key findings only.",
         "labels": {"task_type": "long_documents", "output_length": "medium", "need_level": "high", "input_size": "large"}},
        {"title": "Write quiz", "why": "practice", "say_less_prompt": "10 questions, no explanations.",
         "labels": {"task_type": "instructions", "output_length": "short", "need_level": "basic", "input_size": "small"}},
    ]
}


class FakeResponse:
    def __init__(self, text, tokens=400):
        self.text = text
        self.usage_metadata = type("U", (), {"candidates_token_count": tokens, "prompt_token_count": 900})()


def fake_generate(replies):
    calls = []

    def generate(prompt, schema):
        calls.append(prompt)
        return FakeResponse(replies[min(len(calls), len(replies)) - 1])
    return generate, calls


def test_plan_task_returns_plan_and_footprint(monkeypatch):
    import json
    generate, _ = fake_generate([json.dumps(GOOD)])
    monkeypatch.setattr(agents, "_generate", generate)
    plan, footprint, log = agents.plan_task("Teacher", "course from 3 papers", "energy")
    assert isinstance(plan, Plan) and 2 <= len(plan.steps) <= 12
    assert footprint.energy_wh > 0
    assert log[0].agent == "planner"


def test_invalid_once_then_valid_retries(monkeypatch):
    import json
    generate, calls = fake_generate(["not json", json.dumps(GOOD)])
    monkeypatch.setattr(agents, "_generate", generate)
    plan, _, _ = agents.plan_task("Teacher", "course", "energy")
    assert len(calls) == 2 and len(plan.steps) == 2


def test_invalid_twice_raises(monkeypatch):
    generate, calls = fake_generate(["not json", '{"steps": [{"title": "x"}]}'])
    monkeypatch.setattr(agents, "_generate", generate)
    with pytest.raises(agents.PlanningError):
        agents.plan_task("Teacher", "course", "energy")
    assert len(calls) == 2


def test_too_many_steps_is_invalid(monkeypatch):
    import json
    fourteen = {"steps": GOOD["steps"] * 7}
    generate, _ = fake_generate([json.dumps(fourteen), json.dumps(fourteen)])
    monkeypatch.setattr(agents, "_generate", generate)
    with pytest.raises(agents.PlanningError):
        agents.plan_task("Teacher", "course", "energy")


def test_plan_accepts_twelve_steps(monkeypatch):
    import json
    twelve = {"steps": GOOD["steps"] * 6}
    generate, _ = fake_generate([json.dumps(twelve)])
    monkeypatch.setattr(agents, "_generate", generate)
    plan, _, _ = agents.plan_task("Teacher", "course", "energy")
    assert len(plan.steps) == 12


def test_planner_prompt_asks_for_useful_steps_only():
    assert "as many steps as the work genuinely needs" in agents.PLANNER_PROMPT


def _steps():
    from mindshift.api import build_step
    plan = Plan.model_validate(GOOD)
    return [build_step(s, "energy") for s in plan.steps]


def test_reviewer_raises_need_and_logs(monkeypatch):
    import json
    change = {"ok": False, "changes": [{"step_index": 1, "field": "need_level", "new_value": "standard", "reason": "it's for an exam"}]}
    generate, calls = fake_generate([json.dumps(change), json.dumps({"ok": True, "changes": []})])
    monkeypatch.setattr(agents, "_generate", generate)
    steps, spent, log = agents.review_plan("Teacher", "quiz for the exam", _steps(), "energy")
    assert steps[1].labels.need_level == "standard"
    assert any(e.agent == "reviewer" for e in log) and any(e.agent == "engine" for e in log)
    assert spent.energy_wh > 0 and len(calls) == 2


def test_reviewer_ok_changes_nothing(monkeypatch):
    import json
    generate, calls = fake_generate([json.dumps({"ok": True, "changes": []})])
    monkeypatch.setattr(agents, "_generate", generate)
    before = _steps()
    after, _, _ = agents.review_plan("Teacher", "x", before, "energy")
    assert [s.labels for s in after] == [s.labels for s in before] and len(calls) == 1


def test_reviewer_at_most_two_rounds(monkeypatch):
    import json
    change = {"ok": False, "changes": [{"step_index": 0, "field": "output_length", "new_value": "short", "reason": "r"}]}
    generate, calls = fake_generate([json.dumps(change)] * 5)
    monkeypatch.setattr(agents, "_generate", generate)
    agents.review_plan("Teacher", "x", _steps(), "energy")
    assert len(calls) == 2


def test_reviewer_ignores_invalid_values(monkeypatch):
    import json
    change = {"ok": False, "changes": [{"step_index": 9, "field": "need_level", "new_value": "high", "reason": "r"},
                                       {"step_index": 0, "field": "need_level", "new_value": "extreme", "reason": "r"}]}
    generate, _ = fake_generate([json.dumps(change), json.dumps({"ok": True, "changes": []})])
    monkeypatch.setattr(agents, "_generate", generate)
    before = _steps()
    after, _, _ = agents.review_plan("Teacher", "x", before, "energy")
    assert [s.labels for s in after] == [s.labels for s in before]


def test_reviewer_failure_keeps_plan(monkeypatch):
    generate, _ = fake_generate(["garbage", "garbage"])
    monkeypatch.setattr(agents, "_generate", generate)
    before = _steps()
    after, _, log = agents.review_plan("Teacher", "x", before, "energy")
    assert [s.labels for s in after] == [s.labels for s in before]


def test_assistant_switches_priority_to_water(monkeypatch):
    import json
    reply = {"reply": "Switched to water.", "priority": "water", "changes": []}
    generate, _ = fake_generate([json.dumps(reply)])
    monkeypatch.setattr(agents, "_generate", generate)
    text, steps, log, priority = agents.assist("Water is scarce here", _steps(), "energy")
    assert priority == "water" and text == "Switched to water."
    from mindshift.engine import find_models
    assert steps[0].choice.model == find_models(steps[0].labels, "water")[0].model
    assert log[0].agent == "assistant"


def test_assistant_applies_label_change(monkeypatch):
    import json
    reply = {"reply": "Raised step 2.", "priority": None,
             "changes": [{"step_index": 1, "field": "need_level", "new_value": "high", "reason": "user asked"}]}
    generate, _ = fake_generate([json.dumps(reply)])
    monkeypatch.setattr(agents, "_generate", generate)
    _, steps, _, priority = agents.assist("Make step 2 more accurate", _steps(), "energy")
    assert steps[1].labels.need_level == "high" and priority == "energy"


def test_agent_model_defaults_to_available_lite_model(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert agents.agent_model() == "gemini-3.5-flash-lite"
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")
    assert agents.agent_model() == "gemini-3.5-flash"


def test_network_error_twice_becomes_planning_error(monkeypatch):
    def down(prompt, schema):
        raise ConnectionError("503 overloaded")
    monkeypatch.setattr(agents, "_generate", down)
    with pytest.raises(agents.PlanningError):
        agents.plan_task("Teacher", "course", "energy")


def test_reviewer_network_error_keeps_plan(monkeypatch):
    def down(prompt, schema):
        raise ConnectionError("503 overloaded")
    monkeypatch.setattr(agents, "_generate", down)
    before = _steps()
    after, _, _ = agents.review_plan("Teacher", "x", before, "energy")
    assert [s.labels for s in after] == [s.labels for s in before]


def test_planner_prompt_says_priority_is_not_the_topic(monkeypatch):
    import json
    generate, calls = fake_generate([json.dumps(GOOD)])
    monkeypatch.setattr(agents, "_generate", generate)
    agents.plan_task("Teacher", "course on climate change", "water")
    prompt = calls[0]
    assert "Resource to save first (not the topic of the work): water" in prompt
    assert "What matters to the user: water" not in prompt
