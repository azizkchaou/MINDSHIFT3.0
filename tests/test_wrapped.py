import pytest

from mindshift.data import FULL_CSV

pytestmark = pytest.mark.skipif(not FULL_CSV.exists(), reason="needs the full dataset")

from mindshift import wrapped  # noqa: E402


def msg(sender, text, model=None, when="2026-11-09T10:00:00.000000Z"):
    m = {"uuid": "u", "text": text, "content": [], "sender": sender, "created_at": when,
         "updated_at": when, "attachments": [], "files": [], "parent_message_uuid": "p"}
    if model:
        m["model"] = model
    return m


def conv(title, messages, when="2026-11-09T10:00:00.000000Z", synthetic=False):
    c = {"uuid": title, "name": title, "summary": "", "created_at": when, "updated_at": when,
         "account": {"uuid": "a"}, "chat_messages": messages}
    if synthetic:
        c["synthetic"] = True
    return c


EXPORT = [
    conv("Fix a typo", [msg("human", "fix this typo"), msg("assistant", "x" * 1200, "Claude 4.1 Opus")], synthetic=True),
    conv("Debug", [msg("human", "my code crashes"), msg("assistant", "y" * 4000, "Claude 4.5 Sonnet")]),
    conv("Old one", [msg("human", "hello"), msg("assistant", "z" * 400)], when="2024-01-01T10:00:00.000000Z"),
    conv("Other vendor", [msg("human", "hi"), msg("assistant", "w" * 400, "gpt-4o-mystery")]),
]


def test_parse_counts_replies_and_tokens():
    convs = wrapped.parse_export(EXPORT)
    assert len(convs) == 4
    assert convs[0]["replies"][0]["tokens"] == 300  # 1200 chars / 4
    assert convs[0]["synthetic"] is True


def test_missing_model_is_estimated_and_unknown_is_skipped():
    convs = wrapped.parse_export(EXPORT)
    assert convs[2]["replies"][0]["estimated"] is True and convs[2]["replies"][0]["model"] == "Claude 4.5 Sonnet"
    assert convs[3]["replies"][0]["skipped"] is True


def test_dates_are_clamped_into_dataset_range():
    convs = wrapped.parse_export(EXPORT)
    assert str(convs[2]["date"]) == "2025-09-10"


def test_no_consent_makes_no_llm_call(monkeypatch):
    from mindshift import agents

    def no_llm(*a, **k):
        raise AssertionError("LLM called")
    monkeypatch.setattr(agents, "_generate", no_llm)
    out = wrapped.build_wrapped(EXPORT, consent=False)
    assert out["cards"]["saveable_pct"] is None and out["smart"] is None
    assert out["counts"] == {"conversations": 4, "synthetic": 1, "estimated": 1, "skipped": 1}
    assert out["actual"].energy_wh > 0
    assert out["cards"]["most_expensive"]["title"] == "Debug"


def test_consent_computes_saving(monkeypatch):
    from mindshift.schemas import StepLabels
    labels = [StepLabels(task_type="instructions", output_length="short", need_level="basic", input_size="small"),
              StepLabels(task_type="code", output_length="medium", need_level="high", input_size="small"),
              StepLabels(task_type="general", output_length="short", need_level="basic", input_size="small"),
              StepLabels(task_type="general", output_length="short", need_level="basic", input_size="small")]
    monkeypatch.setattr(wrapped, "label_conversations", lambda convs, **_: (labels, wrapped.Impact()))
    out = wrapped.build_wrapped(EXPORT, consent=True)
    # Quality first: when a reply came from a model below the bar, the smart pick can cost more.
    assert out["smart"].energy_wh > 0
    assert 0 <= out["cards"]["saveable_pct"] <= 100
    assert out["cards"]["profile"] in {"The Overkiller", "The Novelist", "The Sober User"}


def test_smart_priced_on_same_snapshot_as_actual(monkeypatch):
    from mindshift.schemas import StepLabels
    seen = []
    real = wrapped.impact_for_tokens
    def spy(model, tokens, cat=None):
        seen.append(cat is not None)
        return real(model, tokens, cat)
    monkeypatch.setattr(wrapped, "impact_for_tokens", spy)
    lab = StepLabels(task_type="general", output_length="short", need_level="basic", input_size="small")
    monkeypatch.setattr(wrapped, "label_conversations", lambda convs, **_: ([lab] * len(convs), wrapped.Impact()))
    wrapped.build_wrapped(EXPORT[:2], consent=True)
    assert all(seen)  # every footprint (actual and smart) priced on an explicit dated catalog


def test_snapshot_without_the_needed_length_uses_nearest_one_that_has_it(monkeypatch):
    # 2025-12-25 only has Long rows; a short, basic chat must still get a smart pick (was IndexError).
    from mindshift.schemas import StepLabels
    lab = StepLabels(task_type="general", output_length="short", need_level="basic", input_size="small")
    monkeypatch.setattr(wrapped, "label_conversations", lambda convs, **_: ([lab] * len(convs), wrapped.Impact()))
    export = [conv("Long-only day", [msg("human", "hi"), msg("assistant", "x" * 800, "Claude 4.5 Sonnet")],
                   when="2025-12-25T10:00:00.000000Z")]
    out = wrapped.build_wrapped(export, consent=True)
    assert out["smart"].energy_wh > 0
