import pytest

from mindshift.data import FULL_CSV

pytestmark = pytest.mark.skipif(not FULL_CSV.exists(), reason="needs the full dataset")

from mindshift import react_agent  # noqa: E402
from mindshift.agents import PlanningError  # noqa: E402
from mindshift.engine import NO_AI, evaluate_workflow, find_models, step_model  # noqa: E402
from mindshift.react_agent import MAX_TURNS, Turn, plan_with_agent  # noqa: E402
from mindshift.schemas import StepLabels  # noqa: E402

STEPS = [
    {"title": "Grade the quizzes", "why": "fair marks", "prompt": "Grade each answer, think briefly, then answer.",
     "task_type": "math", "output_length": "medium", "need_level": "high", "input_size": "small"},
    {"title": "Compute the class average", "why": "report", "prompt": "Average of the marks.",
     "task_type": "math", "output_length": "short", "need_level": "basic", "input_size": "small"},
    {"title": "Write feedback", "why": "help students", "prompt": "Two sentences per student.",
     "task_type": "general", "output_length": "medium", "need_level": "standard", "input_size": "small"},
]
PROPOSE = ("propose_steps", {"reason": "three steps", "steps": STEPS})
FINISH = ("finish", {"summary": "Done."})


def scripted(*turns, tokens=300):
    """Replace Gemini with a fixed list of turns; returns the list of histories it was called with."""
    seen = []

    def turn(history, tools=None):
        seen.append(list(history))
        calls = turns[min(len(seen), len(turns)) - 1]
        return Turn(calls=list(calls), tokens=tokens, content=f"model turn {len(seen)}")
    return turn, seen


def run(monkeypatch, *turns):
    turn, seen = scripted(*turns)
    monkeypatch.setattr(react_agent, "_agent_turn", turn)
    steps, spent, log = plan_with_agent("A teacher", "grade quizzes, average, feedback", "balanced")
    return steps, spent, log, seen


def test_propose_then_finish(monkeypatch):
    steps, spent, log, seen = run(monkeypatch, [PROPOSE], [FINISH])
    assert [s.title for s in steps] == [s["title"] for s in STEPS]
    assert len(seen) == 2 and spent.energy_wh > 0
    # the engine, not the agent, picked every model
    for s in steps:
        assert s.choice.model == find_models(s.labels, "balanced")[0].model
    kinds = [e.kind for e in log]
    assert "thought" in kinds and "action" in kinds and "observation" in kinds
    assert log[-1].message == "Done."


def test_tool_results_go_back_to_the_agent(monkeypatch):
    _, _, _, seen = run(monkeypatch, [PROPOSE], [FINISH])
    role, results = seen[1][-1]
    assert role == "tool" and results[0][0] == "propose_steps"
    assert results[0][1]["steps"][0]["model"]  # the agent observes the engine's pick


def test_mark_as_function_costs_nothing(monkeypatch):
    mark = ("mark_as_function", {"reason": "an average is arithmetic", "step": 2, "tool": "Spreadsheet",
                                 "how": "Spreadsheet: =AVERAGE(B2:B31)"})
    steps, _, log, _ = run(monkeypatch, [PROPOSE], [mark, FINISH])
    assert steps[1].tool.name == "Spreadsheet" and steps[1].tool.how == "=AVERAGE(B2:B31)"
    assert step_model(steps[1]) is None
    result = evaluate_workflow([(s.labels, step_model(s)) for s in steps], "balanced")
    assert result["per_step"][1].model == NO_AI and result["per_step"][1].impact.energy_wh == 0
    with_ai = evaluate_workflow([(s.labels, s.choice.model) for s in steps], "balanced")
    assert result["totals"].energy_wh < with_ai["totals"].energy_wh
    # baselines still run every step on one model: using AI for everything
    assert result["baselines"][0].impact.energy_wh == with_ai["baselines"][0].impact.energy_wh
    assert any("needs no AI" in e.message for e in log)


def test_relabel_repicks_through_the_engine(monkeypatch):
    relabel = ("relabel_step", {"reason": "feedback follows a rubric", "step": 3, "field": "task_type", "value": "instructions"})
    steps, _, _, _ = run(monkeypatch, [PROPOSE], [relabel, FINISH])
    assert steps[2].labels.task_type == "instructions"
    assert steps[2].choice.model == find_models(steps[2].labels, "balanced")[0].model


def test_remove_step(monkeypatch):
    steps, _, _, _ = run(monkeypatch, [PROPOSE], [("remove_step", {"reason": "dup", "step": 2}), FINISH])
    assert [s.title for s in steps] == ["Grade the quizzes", "Write feedback"]


def test_bad_calls_return_errors_the_agent_can_fix(monkeypatch):
    bad = [("relabel_step", {"reason": "r", "step": 9, "field": "task_type", "value": "code"}),
           ("relabel_step", {"reason": "r", "step": 1, "field": "task_type", "value": "poetry"}),
           ("compare_models", {"reason": "r", "step": 1, "model": "Not A Model"}),
           ("no_such_tool", {})]
    steps, _, _, seen = run(monkeypatch, [PROPOSE], bad, [FINISH])
    results = seen[2][-1][1]
    assert all("error" in r for _, r in results)
    assert steps[0].labels.task_type == "math"  # nothing changed


def test_tools_before_a_plan_are_errors(monkeypatch):
    steps, _, _, seen = run(monkeypatch, [("finish", {"summary": "x"})], [PROPOSE], [FINISH])
    assert "error" in seen[1][-1][1][0][1] and len(steps) == 3


def test_turn_cap_keeps_the_plan(monkeypatch):
    steps, _, log, seen = run(monkeypatch, [PROPOSE], *[[("evaluate_plan", {"reason": "check"})]] * 10)
    assert len(seen) == MAX_TURNS and len(steps) == 3
    assert "step limit" in log[-1].message


def test_no_valid_plan_raises_with_spent(monkeypatch):
    turn, _ = scripted([("finish", {"summary": "x"})])
    monkeypatch.setattr(react_agent, "_agent_turn", turn)
    with pytest.raises(PlanningError) as e:
        plan_with_agent("x", "y", "balanced")
    assert e.value.spent.energy_wh > 0


def test_wrong_step_count_is_an_error(monkeypatch):
    one = ("propose_steps", {"reason": "r", "steps": STEPS[:1]})
    turn, seen = scripted([one], [PROPOSE], [FINISH])
    monkeypatch.setattr(react_agent, "_agent_turn", turn)
    steps, _, _ = plan_with_agent("x", "y", "balanced")
    assert "error" in seen[1][-1][1][0][1] and len(steps) == 3


def test_network_failure_raises_planning_error(monkeypatch):
    def down(history, tools=None):
        raise ConnectionError("503")
    monkeypatch.setattr(react_agent, "_agent_turn", down)
    with pytest.raises(PlanningError):
        plan_with_agent("x", "y", "balanced")


def test_every_number_comes_from_the_engine(monkeypatch):
    # the agent's own text can't carry numbers into the result: the steps hold the engine's impacts
    steps, _, _, _ = run(monkeypatch, [PROPOSE], [FINISH])
    for s in steps:
        assert s.choice.impact == find_models(s.labels, "balanced")[0].impact


def test_function_step_survives_assistant_edit(monkeypatch):
    import json
    from mindshift import agents
    mark = ("mark_as_function", {"reason": "r", "step": 2, "tool": "Spreadsheet", "how": "=AVERAGE(B:B)"})
    steps, _, _, _ = run(monkeypatch, [PROPOSE], [mark, FINISH])
    reply = {"reply": "ok", "priority": "water",
             "changes": [{"step_index": 1, "field": "output_length", "new_value": "medium", "reason": "r"}]}

    class R:
        text = json.dumps(reply)
        usage_metadata = type("U", (), {"candidates_token_count": 10})()
    monkeypatch.setattr(agents, "_generate", lambda prompt, schema: R())
    _, after, _, _ = agents.assist("water matters", steps, "balanced")
    assert after[1].tool is not None and after[1].tool.how == "=AVERAGE(B:B)"


def test_function_choice_labels():
    labels = StepLabels(task_type="math", output_length="short", need_level="basic", input_size="small")
    r = evaluate_workflow([(labels, None)], "balanced")
    assert r["per_step"][0].meets_need and r["totals"].water_ml == 0


def test_unknown_model_suggests_exact_names(monkeypatch):
    wrong = ("compare_models", {"reason": "user asked", "step": 1, "model": "GPT-5"})
    _, _, log, seen = run(monkeypatch, [PROPOSE], [wrong], [FINISH])
    error = seen[2][-1][1][0][1]["error"]
    assert "GPT-5 (high)" in error
    assert any(e.kind == "observation" and "refused" in e.message for e in log)


def test_prompt_keeps_model_questions_out_of_the_steps():
    assert "Never add a step about choosing, comparing" in react_agent.AGENT_PROMPT


# ---------- chat assistant ----------

def _plan(monkeypatch):
    steps, _, _, _ = run(monkeypatch, [PROPOSE], [FINISH])
    return steps


def chat(monkeypatch, steps, *turns, message="why?"):
    from mindshift.react_agent import chat_with_agent
    turn, seen = scripted(*turns)
    monkeypatch.setattr(react_agent, "_agent_turn", turn)
    return chat_with_agent(message, steps, "balanced", [{"role": "user", "text": "earlier"}]), seen


def test_chat_explains_with_engine_facts(monkeypatch):
    steps = _plan(monkeypatch)
    (reply, after, log, priority, cost), seen = chat(
        monkeypatch, steps, [("explain_step", {"reason": "user asks why", "step": 1})], [("reply", {"text": "Because."})])
    result = seen[1][-1][1][0][1]
    assert "bar" in result["explanation"] and reply == "Because." and cost.energy_wh > 0
    for r in result["lighter_models_below_the_bar"]:
        assert r["score"] < r["quality_bar"]
    assert all(e.agent in ("assistant", "engine") for e in log)
    assert "earlier" in seen[0][0][1]  # the conversation reaches the agent


def test_chat_set_priority_repicks(monkeypatch):
    steps = _plan(monkeypatch)
    (_, after, _, priority, _), _ = chat(
        monkeypatch, steps, [("set_priority", {"reason": "water", "priority": "water"}), ("reply", {"text": "ok"})])
    assert priority == "water"
    assert after[0].choice.model == find_models(after[0].labels, "water")[0].model


def test_chat_use_ai_undoes_a_function_step(monkeypatch):
    steps = _plan(monkeypatch)
    mark = ("mark_as_function", {"reason": "r", "step": 2, "tool": "Excel", "how": "=AVERAGE(B:B)"})
    (_, marked, _, _, _), _ = chat(monkeypatch, steps, [mark, ("reply", {"text": "ok"})])
    assert marked[1].tool is not None
    (_, back, _, _, _), _ = chat(monkeypatch, marked, [("use_ai", {"reason": "r", "step": 2}), ("reply", {"text": "ok"})])
    assert back[1].tool is None


def test_chat_cannot_rebuild_the_plan(monkeypatch):
    steps = _plan(monkeypatch)
    (_, after, _, _, _), seen = chat(monkeypatch, steps, [PROPOSE], [("reply", {"text": "ok"})])
    assert "error" in seen[1][-1][1][0][1] and [s.title for s in after] == [s.title for s in steps]


def test_chat_without_reply_raises(monkeypatch):
    steps = _plan(monkeypatch)
    with pytest.raises(PlanningError):
        chat(monkeypatch, steps, [("evaluate_plan", {"reason": "r"})])


def test_clean_how_tidies_code_for_display():
    from mindshift.react_agent import clean_how
    assert clean_how("`import pandas as pd; df = pd.read_csv('g.csv'); print(df)`", "Python") == \
        "import pandas as pd\ndf = pd.read_csv('g.csv')\nprint(df)"
    assert clean_how("Excel: =RANK(B2; B$2:B$31)", "Excel") == "=RANK(B2; B$2:B$31)"  # formulas stay on one line
    assert clean_how("```python\nx = sorted(s)\n```", "Python") == "x = sorted(s)"
    assert clean_how("python - sorted(x)", "Python") == "sorted(x)"


def test_prompts_keep_one_kind_of_work_per_step():
    assert "never merge work that needs different skills" in react_agent.AGENT_PROMPT
    assert "Keep one kind of work per step" in react_agent.CHAT_PROMPT


# ---------- the assistant acts on the step the user means ----------

def test_chat_tools_must_name_the_step():
    for tool in react_agent.CHAT_TOOLS:
        if "step" in tool["parameters"]["properties"]:
            assert "title" in tool["parameters"]["required"], tool["name"]
    for tool in react_agent.PLANNER_TOOLS:  # the planner names steps by number only, as before
        assert "title" not in tool["parameters"]["properties"]


def test_wrong_title_is_refused_and_changes_nothing(monkeypatch):
    steps = _plan(monkeypatch)
    wrong = steps[2].title
    (_, after, log, _, _), seen = chat(
        monkeypatch, steps, [("remove_step", {"reason": "r", "step": 1, "title": wrong})], [("reply", {"text": "Which one?"})])
    error = seen[1][-1][1][0][1]["error"]
    assert steps[0].title in error and wrong in error  # tells the agent what step 1 really is
    assert [s.title for s in after] == [s.title for s in steps]
    assert any("refused" in e.message for e in log)


def test_title_match_is_loose():
    from mindshift.react_agent import same_title
    assert same_title("correct quizzes", "Correct quizzes")
    assert same_title("Correct the quizzes", "Correct quizzes")
    assert same_title("Grade quizzes!", "Grade quizzes")
    assert not same_title("Write personal feedback", "Correct quizzes")
    assert not same_title("", "Correct quizzes")


def test_chat_plan_shows_each_steps_work(monkeypatch):
    steps = _plan(monkeypatch)
    _, seen = chat(monkeypatch, steps, [("reply", {"text": "ok"})])
    assert steps[0].why in seen[0][0][1]


def test_last_turn_offers_only_the_end_tool(monkeypatch):
    from mindshift.react_agent import CHAT_MAX_TURNS, chat_with_agent
    steps = _plan(monkeypatch)
    offered = []

    def turn(history, tools=None):
        offered.append([t["name"] for t in tools])
        if len(offered) < CHAT_MAX_TURNS:
            return Turn(calls=[("evaluate_plan", {"reason": "r"})], tokens=10)
        return Turn(calls=[("reply", {"text": "Here is the answer."})], tokens=10)
    monkeypatch.setattr(react_agent, "_agent_turn", turn)
    reply, *_ = chat_with_agent("totals?", steps)
    assert reply == "Here is the answer."
    assert offered[-1] == ["reply"] and len(offered[0]) > 1
