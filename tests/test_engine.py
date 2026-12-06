import pytest

from mindshift.data import FULL_CSV
from mindshift.schemas import StepLabels

pytestmark = pytest.mark.skipif(not FULL_CSV.exists(), reason="needs the full dataset")

from mindshift.engine import QUALITY_MARGIN, _rows_and_threshold, baselines, evaluate_workflow, find_models, impact_for_tokens  # noqa: E402
from mindshift.catalog import load_catalog  # noqa: E402


def L(task, length="medium", need="standard", size="small"):
    return StepLabels(task_type=task, output_length=length, need_level=need, input_size=size)


TEACHER = [L("long_documents", "medium", "high", "large"), L("general", "long", "standard"), L("instructions", "short", "basic")]


def test_high_code_meets_threshold():
    choice, alts = find_models(L("code", need="high"))
    assert choice.meets_need and choice.score >= choice.threshold
    assert len(alts) <= 3
    assert all(a.meets_need for a in alts)


def test_alternatives_sorted_by_priority():
    choice, alts = find_models(L("general"), priority="water")
    waters = [choice.impact.water_ml] + [a.impact.water_ml for a in alts]
    assert waters == sorted(waters)


def test_impossible_need_flags_not_crash():
    choice, _ = find_models(L("long_documents", "short", "high", "large"))
    assert isinstance(choice.meets_need, bool)


def test_no_qualifying_model_returns_best_scorer_flagged(monkeypatch):
    cat = load_catalog().copy()
    cat["context_tokens"] = 1_000  # nothing fits a large input
    choice, alts = find_models(L("code", size="large"), cat=cat)
    assert choice.meets_need is False and alts == []


def test_tokens_monotonic():
    values = [impact_for_tokens("GPT-5 (high)", t).energy_wh for t in (100, 300, 700, 1000, 1500, 3000)]
    assert values == sorted(values)


def test_evaluate_scales():
    steps = [(lab, find_models(lab)[0].model) for lab in TEACHER]
    one = evaluate_workflow(steps, scale=1)
    many = evaluate_workflow(steps, scale=52)
    assert abs(many["totals"].energy_wh - 52 * one["totals"].energy_wh) < 1e-6
    assert len(many["per_step"]) == 3


def test_std_is_sum():
    steps = [(lab, find_models(lab)[0].model) for lab in TEACHER]
    result = evaluate_workflow(steps)
    assert abs(result["totals"].energy_std - sum(s.impact.energy_std for s in result["per_step"])) < 1e-9


def test_below_need_model_is_flagged():
    lab = L("code", need="high")
    worst = load_catalog()
    worst = worst[(worst["length"] == "Medium")].sort_values("score_code").iloc[0]["Model"]
    result = evaluate_workflow([(lab, worst)])
    assert result["per_step"][0].meets_need is False


def test_baselines_names_and_plan_saves():
    names = [b.name for b in baselines(TEACHER)]
    assert names == ["Best single model", "GPT-5 (high)", "GPT-5 mini (medium)"]
    steps = [(lab, find_models(lab)[0].model) for lab in TEACHER]
    result = evaluate_workflow(steps)
    assert result["totals"].energy_wh < result["baselines"][1].impact.energy_wh


def test_evaluate_is_fast():
    import time
    steps = [(lab, find_models(lab)[0].model) for lab in TEACHER]
    evaluate_workflow(steps)  # warm the cache
    start = time.perf_counter()
    evaluate_workflow(steps)
    assert time.perf_counter() - start < 0.5


def test_baselines_report_steps_meeting_need():
    for b in baselines(TEACHER):
        assert 0 <= b.steps_meeting_need <= len(TEACHER)
    best = baselines(TEACHER)[0]
    assert best.steps_meeting_need == max(b.steps_meeting_need for b in baselines(TEACHER))


@pytest.mark.parametrize("need", ["basic", "standard", "high"])
def test_threshold_is_best_minus_margin_for_every_need(need):
    _, fits, threshold = _rows_and_threshold(L("code", need=need), load_catalog())
    best = fits.loc[~fits["legacy"], "score_code"].max()
    assert threshold == pytest.approx(best - QUALITY_MARGIN)


def test_large_input_best_is_taken_among_models_that_fit():
    _, fits, threshold = _rows_and_threshold(L("long_documents", need="standard", size="large"), load_catalog())
    assert threshold == pytest.approx(fits.loc[~fits["legacy"], "score_long_documents"].max() - QUALITY_MARGIN)


def test_pick_is_within_three_points_of_best():
    choice, alts = find_models(L("general", need="basic"))
    assert all(c.score >= c.threshold for c in [choice, *alts])
    assert QUALITY_MARGIN == 3.0


def test_balanced_is_default_and_picks_min_balanced_key():
    from mindshift.engine import _with_balanced, _rows_and_threshold
    cat = load_catalog()
    labels = L("general")
    assert find_models(labels)[0].model == find_models(labels, "balanced")[0].model
    _, fits, threshold = _rows_and_threshold(labels, cat)
    q = _with_balanced(fits[fits["score_general"] >= threshold], cat, labels)
    assert find_models(labels)[0].model == q.sort_values("balanced").iloc[0]["Model"]


def test_balanced_handles_zero_median():
    import numpy as np
    from mindshift.data import WATER
    from mindshift.engine import _with_balanced
    cat = load_catalog().copy()
    cat[WATER] = 0.0
    rows = _with_balanced(cat[cat["length"] == "Medium"], cat, L("general"))
    assert np.isfinite(rows["balanced"]).all()
