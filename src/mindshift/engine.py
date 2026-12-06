"""The deterministic engine: picks models and computes every number GreenFlow shows.

No LLM here. Rule: quality first. For each step, only models scoring within QUALITY_MARGIN points
of the best model on that step's benchmark are eligible; among them, take the one with the lowest
impact on the user's priority ("balanced" by default: energy, CO2 and water weighted equally).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from mindshift.catalog import LENGTHS, TASK_BENCHMARKS, load_catalog, row_for
from mindshift.data import CARBON, ENERGY, WATER
from mindshift.schemas import Baseline, Impact, ModelChoice, PlannedStep, StepLabels, StepResult

PRIORITY_COLUMN = {"balanced": "balanced", "energy": ENERGY, "carbon": CARBON, "water": WATER}
STD = {ENERGY: "Std Combined Energy (Wh)", CARBON: "Std Combined Carbon (gCO2e)",
       WATER: "Std Combined Water (Site & Source, mL)"}
LARGE_INPUT_TOKENS = 128_000
QUALITY_MARGIN = 3.0  # benchmark points below the best eligible model
BASELINE_MODELS = ["GPT-5 (high)", "GPT-5 mini (medium)"]
_FIELDS = ("energy_wh", "carbon_g", "water_ml")


# ---------- Impact arithmetic ----------

def add(a: Impact, b: Impact) -> Impact:
    return Impact(**{k: getattr(a, k) + getattr(b, k) for k in Impact.model_fields})


def scale(i: Impact, factor: float) -> Impact:
    return Impact(**{k: getattr(i, k) * factor for k in Impact.model_fields})


_scale_impact = scale  # evaluate_workflow's `scale` parameter shadows the function


def total(impacts) -> Impact:
    out = Impact()
    for i in impacts:
        out = add(out, i)  # Std summed: conservative bound (errors share hosts, not independent)
    return out


def _impact(row: pd.Series) -> Impact:
    vals = {}
    for field, col in zip(_FIELDS, (ENERGY, CARBON, WATER)):
        vals[field] = float(row[col])
        vals[field.split("_")[0] + "_std"] = float(row[STD[col]]) if pd.notna(row[STD[col]]) else 0.0
    return Impact(**vals)


# ---------- Model choice ----------

def _cat(cat):
    return load_catalog() if cat is None else cat


def _rows_and_threshold(labels: StepLabels, cat: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, float]:
    """(all scored rows at this length, rows that fit the input, quality threshold)."""
    score = f"score_{labels.task_type}"
    at_length = cat[(cat["length"] == LENGTHS[labels.output_length]) & cat[score].notna()]
    fits = at_length
    if labels.input_size == "large":
        fits = at_length[at_length["context_tokens"].fillna(0) >= LARGE_INPUT_TOKENS]
    # The best result reachable for this step: models that can read the input, legacy ones left out.
    pool = fits.loc[~fits["legacy"], score]
    if pool.empty:
        pool = fits[score]
    if pool.empty:
        pool = at_length[score]
    if pool.empty:
        return at_length, fits, float("inf")
    threshold = float(pool.max()) - QUALITY_MARGIN  # need_level no longer lowers the bar
    return at_length, fits, threshold


def _choice(row: pd.Series, labels: StepLabels, threshold: float, meets: bool | None = None) -> ModelChoice:
    score = row.get(f"score_{labels.task_type}")
    score = None if pd.isna(score) else float(score)
    if meets is None:
        meets = score is not None and score >= threshold
    ttft = row.get("First AnswerToken (s)")
    return ModelChoice(
        model=row["Model"], host=row["Host"], score=score,
        benchmark=" + ".join(TASK_BENCHMARKS[labels.task_type]), threshold=round(threshold, 2),
        meets_need=bool(meets), ttft_s=None if pd.isna(ttft) else float(ttft), impact=_impact(row),
    )


def _with_balanced(rows: pd.DataFrame, cat: pd.DataFrame, labels: StepLabels) -> pd.DataFrame:
    """Add a `balanced` column: energy, CO2 and water, each divided by its median over every model
    at this answer length, summed. Each resource then counts the same."""
    at_length = cat[cat["length"] == LENGTHS[labels.output_length]]
    out = rows.copy()
    out["balanced"] = 0.0
    for col in (ENERGY, CARBON, WATER):
        median = at_length[col].median()
        out["balanced"] += out[col] / (median if pd.notna(median) and median > 0 else 1.0)
    return out


def find_models(labels: StepLabels, priority: str = "balanced", cat=None, k: int = 3) -> tuple[ModelChoice, list[ModelChoice]]:
    cat = _cat(cat)
    at_length, fits, threshold = _rows_and_threshold(labels, cat)
    score = f"score_{labels.task_type}"
    qualifying = fits[fits[score] >= threshold]
    if priority == "balanced":
        qualifying = _with_balanced(qualifying, cat, labels)
    qualifying = qualifying.sort_values(PRIORITY_COLUMN[priority])
    if qualifying.empty:
        fallback = fits if not fits.empty else at_length
        if fallback.empty:
            fallback = cat[cat["length"] == LENGTHS[labels.output_length]]
        best = fallback.sort_values([score, ENERGY], ascending=[False, True]).iloc[0]
        return _choice(best, labels, threshold, meets=False), []
    picks = [_choice(r, labels, threshold) for _, r in qualifying.head(k + 1).iterrows()]
    return picks[0], picks[1:]


def evaluate_step(labels: StepLabels, model: str, cat=None) -> ModelChoice:
    cat = _cat(cat)
    _, _, threshold = _rows_and_threshold(labels, cat)
    choice = _choice(row_for(cat, model, labels.output_length), labels, threshold)
    if labels.input_size == "large":
        ctx = row_for(cat, model, labels.output_length)["context_tokens"]
        if pd.isna(ctx) or ctx < LARGE_INPUT_TOKENS:
            choice.meets_need = False
    return choice


NO_AI = "No AI"


def function_choice(labels: StepLabels, cat=None) -> ModelChoice:
    """A step done by a plain tool (spreadsheet, calculator, script): no model, impact taken as 0.
    ASSUMPTION (declared in the README): a local tool's energy is negligible next to an LLM call;
    the dataset has no figures for it."""
    _, _, threshold = _rows_and_threshold(labels, _cat(cat))
    return ModelChoice(model=NO_AI, host="", score=None, benchmark=" + ".join(TASK_BENCHMARKS[labels.task_type]),
                       threshold=round(threshold, 2), meets_need=True, ttft_s=None, impact=Impact())


def impact_of(model: str, length: str, cat=None) -> Impact:
    return _impact(row_for(_cat(cat), model, length))


def impact_for_tokens(model: str, tokens: float, cat=None) -> Impact:
    """Impact for any output-token count: linear between the dataset's length rows, never decreasing."""
    rows = _cat(cat)
    rows = rows[rows["Model"] == model].sort_values("tokens")
    if rows.empty:
        raise KeyError(model)
    xs = rows["tokens"].to_numpy(dtype=float)
    out = {}
    for field, col in zip(_FIELDS, (ENERGY, CARBON, WATER)):
        for name, column in ((field, col), (field.split("_")[0] + "_std", STD[col])):
            ys = np.maximum.accumulate(rows[column].fillna(0).to_numpy(dtype=float))
            if tokens <= xs[-1] or len(xs) == 1:
                value = float(np.interp(tokens, xs, ys))  # flat below the first row
            else:
                slope = max(0.0, (ys[-1] - ys[-2]) / (xs[-1] - xs[-2]))
                value = float(ys[-1] + slope * (tokens - xs[-1]))
            out[name] = value
    return Impact(**out)


# ---------- Workflows ----------

def baselines(steps: list[StepLabels], cat=None) -> list[Baseline]:
    """Same steps, one model everywhere, long answers. Best single model first.

    Vectorised over the Long rows: this runs on every edit, so it must stay instant.
    """
    cat = _cat(cat)
    long_rows = cat[cat["length"] == "Long"].sort_values(ENERGY).drop_duplicates("Model").set_index("Model")
    met = pd.Series(0, index=long_rows.index)
    for s in steps:
        labels = s.model_copy(update={"output_length": "long"})
        _, _, threshold = _rows_and_threshold(labels, cat)
        ok = long_rows[f"score_{labels.task_type}"] >= threshold
        if labels.input_size == "large":
            ok &= long_rows["context_tokens"].fillna(0) >= LARGE_INPUT_TOKENS
        met += ok.astype(int)
    ranking = pd.DataFrame({"met": met, "energy": long_rows[ENERGY]}).sort_values(["met", "energy"], ascending=[False, True])
    best = ranking.index[0]
    out = []
    for name, model in [("Best single model", best)] + [(m, m) for m in BASELINE_MODELS]:
        n_met = int(met.get(model, 0))
        out.append(Baseline(name=name, model=model, steps_meeting_need=n_met,
                            impact=total(impact_of(model, "long", cat) for _ in steps)))
    return out


def evaluate_workflow(steps: list[tuple[StepLabels, str | None]], priority: str = "balanced", scale: float = 1, cat=None) -> dict:
    """Model None (or "No AI") = the step is done by a plain tool. Baselines still run every step on
    one model: that is what using AI for everything costs."""
    cat = _cat(cat)
    per_step = [function_choice(labels, cat) if model in (None, NO_AI) else evaluate_step(labels, model, cat)
                for labels, model in steps]
    for c in per_step:
        c.impact = _scale_impact(c.impact, scale)
    return {
        "per_step": per_step,
        "totals": total(c.impact for c in per_step),
        "baselines": [b.model_copy(update={"impact": _scale_impact(b.impact, scale)})
                      for b in baselines([labels for labels, _ in steps], cat)],
    }


def compare(labels: StepLabels, model_a: str, model_b: str, cat=None) -> dict:
    a, b = evaluate_step(labels, model_a, cat), evaluate_step(labels, model_b, cat)
    return {
        "score_delta": None if a.score is None or b.score is None else round(b.score - a.score, 1),
        "energy_delta_wh": round(b.impact.energy_wh - a.impact.energy_wh, 3),
        "carbon_delta_g": round(b.impact.carbon_g - a.impact.carbon_g, 3),
        "water_delta_ml": round(b.impact.water_ml - a.impact.water_ml, 3),
        "benchmark": a.benchmark,
    }


def rejected_cheaper(labels: StepLabels, model: str, k: int = 3, cat=None) -> list[dict]:
    """Models lighter than `model` on this step that the quality bar rules out: why the pick isn't cheaper."""
    cat = _cat(cat)
    at_length, fits, threshold = _rows_and_threshold(labels, cat)
    score = f"score_{labels.task_type}"
    mine = row_for(cat, model, labels.output_length)[ENERGY]
    lighter = at_length[(at_length[ENERGY] < mine) & (at_length[score] < threshold)].sort_values(ENERGY)
    lighter = lighter.drop_duplicates("Model").head(k)
    return [{"model": r["Model"], "score": round(float(r[score]), 1), "quality_bar": round(threshold, 1),
             "energy_wh": round(float(r[ENERGY]), 2)} for _, r in lighter.iterrows()]


def explain(labels: StepLabels, model: str, cat=None) -> str:
    c = evaluate_step(labels, model, cat)
    verdict = "meets" if c.meets_need else "is below"
    return (f"{model} scores {c.score} on {c.benchmark}; the bar (best model minus {QUALITY_MARGIN:g} points) is {c.threshold}, "
            f"so it {verdict} the need. Impact at {labels.output_length} length: {c.impact.energy_wh:.2f} Wh, "
            f"{c.impact.carbon_g:.2f} gCO2e, {c.impact.water_ml:.1f} mL (dataset row {model} @ {c.host}).")


# ---------- Steps ----------

def say_less_saving(model: str, labels: StepLabels) -> Impact:
    long, own = impact_of(model, "long"), impact_of(model, labels.output_length)
    return Impact(**{k: max(0.0, getattr(long, k) - getattr(own, k)) for k in Impact.model_fields})


def build_step(step: PlannedStep, priority: str = "balanced") -> StepResult:
    choice, alternatives = find_models(step.labels, priority)
    return StepResult(title=step.title, why=step.why, say_less_prompt=step.say_less_prompt, labels=step.labels,
                      choice=choice, alternatives=alternatives, say_less_saving=say_less_saving(choice.model, step.labels),
                      tool=step.tool)


def step_model(step: StepResult) -> str | None:
    """The model a step runs on, or None when a plain tool does it."""
    return None if step.tool else step.choice.model
