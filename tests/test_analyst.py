import json

import pytest

from mindshift.data import FULL_CSV

pytestmark = pytest.mark.skipif(not FULL_CSV.exists(), reason="needs the full dataset")

from mindshift import agents, analyst, wrapped  # noqa: E402
from mindshift.schemas import StepLabels  # noqa: E402
from test_agents import fake_generate  # noqa: E402
from test_wrapped import EXPORT  # noqa: E402

BASIC = StepLabels(task_type="general", output_length="short", need_level="basic", input_size="small")


def act(tool, **kw):
    return json.dumps({"thought": f"use {tool}", "tool": tool, **kw})


FINISH = act(
    "finish",
    findings=[
        {"headline": "Your heaviest chat was a debugging session", "detail": "It made {r2.share_pct} of your energy; the top two {r1.top_share_pct}."},
        {"headline": "Made up 40% of nothing", "detail": "raw figure, must be dropped"},
        {"headline": "Unknown ref", "detail": "{r9.saved_pct} is not a result"},
    ],
    next_time={"conversation_id": 0, "say_less_prompt": "Fix this typo. Reply with the corrected line only.",
               "labels": BASIC.model_dump()},
)


@pytest.fixture
def labelled(monkeypatch):
    monkeypatch.setattr(wrapped, "label_conversations", lambda convs, **_: ([BASIC] * len(convs), wrapped.Impact()))


def run(monkeypatch, replies):
    generate, calls = fake_generate(replies)
    monkeypatch.setattr(agents, "_generate", generate)
    return wrapped.build_wrapped(EXPORT, consent=True), calls


def test_loop_runs_tools_then_fills_placeholders_from_engine(monkeypatch, labelled):
    out, calls = run(monkeypatch, [act("top_conversations", by="energy", n=2), act("read_conversation", conversation_id=1), FINISH])
    assert len(calls) == 3
    assert "r1 =" in calls[1] and "r2 =" in calls[2]  # each result is sent back to the agent
    findings = out["cards"]["findings"]
    assert [f["headline"] for f in findings] == ["Your heaviest chat was a debugging session"]
    assert "{" not in findings[0]["detail"] and "%" in findings[0]["detail"]
    nt = out["cards"]["next_time"]
    assert nt["title"] == "Fix a typo" and nt["model"] and nt["saved_pct"] is not None
    assert any(e.agent == "analyst" for e in out["agent_log"])


def test_relabel_changes_the_smart_total(monkeypatch, labelled):
    high = {**BASIC.model_dump(), "task_type": "code", "need_level": "high", "output_length": "medium"}
    before, _ = run(monkeypatch, [FINISH])
    after, _ = run(monkeypatch, [act("relabel", conversation_id=1, labels=high, reason="it is real debugging"), FINISH])
    assert after["smart"].energy_wh != before["smart"].energy_wh
    assert any("relabel" in e.message.lower() or "→" in e.message for e in after["agent_log"])


def test_step_cap_forces_an_end(monkeypatch, labelled):
    out, calls = run(monkeypatch, [act("pattern", model_contains="Opus")])  # never finishes
    assert len(calls) == analyst.MAX_STEPS
    assert out["cards"]["findings"] == [] and out["cards"]["saveable_pct"] is not None


def test_broken_agent_falls_back_to_formula_cards(monkeypatch, labelled):
    out, _ = run(monkeypatch, ["not json"])
    assert out["cards"]["findings"] == [] and out["cards"]["next_time"] is None
    assert out["cards"]["habits"]  # formula habits still there


def test_no_consent_runs_no_agent(monkeypatch):
    def no_llm(*a, **k):
        raise AssertionError("LLM called")
    monkeypatch.setattr(agents, "_generate", no_llm)
    out = wrapped.build_wrapped(EXPORT, consent=False)
    assert out["cards"]["findings"] == [] and {e.agent for e in out["agent_log"]} == {"engine"}


def test_raw_figures_are_detected():
    assert analyst.has_raw_figure("saves 12 Wh")
    assert analyst.has_raw_figure("40% of it")
    assert not analyst.has_raw_figure("GPT-5 on 3 chats")


def test_fill_handles_nested_paths_units_and_leftovers():
    res = {"r1": {"conversations": [{"saved_pct": 54.9, "energy_wh": 68.53}]}, "r2": {"count": 15}}
    assert analyst.fill("{r1.conversations.0.saved_pct}% on {r2.count} chats", res) == "55% on 15 chats"
    assert analyst.fill("{r1.conversations.0.energy_wh} Wh", res) == "68.5 Wh"
    assert analyst.fill("{r1.conversations.3.saved_pct}", res) is None
    assert analyst.fill("about {half} of it", res) is None
