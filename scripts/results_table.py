"""Results table for the README and slides: GreenFlow plans vs three baselines.

    python scripts/results_table.py

Runs the engine on the 10 hand-labelled requests in data/eval_requests.json (labels fixed so
the result is reproducible without an LLM). Latest snapshot, priority = energy.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mindshift.engine import evaluate_workflow, find_models, impact_of  # noqa: E402
from mindshift.schemas import StepLabels  # noqa: E402

FIELDS = ("task_type", "output_length", "need_level", "input_size")


def _saving(plan: float, base: float) -> float:
    return round(100 * (1 - plan / base), 1) if base else 0.0


def rows() -> list[dict]:
    out = []
    for item in json.loads((ROOT / "data" / "eval_requests.json").read_text(encoding="utf-8")):
        labels = [StepLabels(**dict(zip(FIELDS, s))) for s in item["steps"]]
        result = evaluate_workflow([(lab, find_models(lab, "energy")[0].model) for lab in labels], "energy")
        t = result["totals"]
        best, high, mini = result["baselines"]
        best_same_lengths = sum(impact_of(best.model, lab.output_length).energy_wh for lab in labels)
        out.append({
            "persona": item["persona"], "request": item["request"], "steps": len(labels),
            "energy_wh": t.energy_wh, "energy_std": t.energy_std, "carbon_g": t.carbon_g, "water_ml": t.water_ml,
            "below_threshold": sum(not c.meets_need for c in result["per_step"]),
            "best_single": f"{best.model} ({best.steps_meeting_need}/{len(labels)} steps met)",
            "saving_vs_best_single": _saving(t.energy_wh, best.impact.energy_wh),
            "saving_vs_best_single_same_lengths": _saving(t.energy_wh, best_same_lengths),
            "saving_vs_gpt5_high": _saving(t.energy_wh, high.impact.energy_wh),
            "saving_vs_gpt5_mini": _saving(t.energy_wh, mini.impact.energy_wh),
            "mini_steps_met": mini.steps_meeting_need,
        })
    return out


def markdown(table: list[dict]) -> str:
    lines = ["| Persona | Request | Plan energy (Wh) | CO2 (g) | Water (mL) | Steps below need | Model choice alone (vs best single, same lengths) | + Say Less (vs best single, long answers) | vs GPT-5 (high) | vs GPT-5 mini (medium) |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in table:
        lines.append(f"| {r['persona']} | {r['request']} | {r['energy_wh']:.2f} ± {r['energy_std']:.2f} | {r['carbon_g']:.2f} | "
                     f"{r['water_ml']:.1f} | {r['below_threshold']} | {r['saving_vs_best_single_same_lengths']}% | {r['saving_vs_best_single']}% | {r['saving_vs_gpt5_high']}% | "
                     f"{r['saving_vs_gpt5_mini']}% (meets {r['mini_steps_met']}/{r['steps']}) |")
    n = len(table)
    mean = lambda k: sum(r[k] for r in table) / n  # noqa: E731
    lines.append(f"| **Mean** | {n} requests | {mean('energy_wh'):.2f} | {mean('carbon_g'):.2f} | {mean('water_ml'):.1f} | "
                 f"{sum(r['below_threshold'] for r in table)} | {mean('saving_vs_best_single_same_lengths'):.0f}% | {mean('saving_vs_best_single'):.0f}% | "
                 f"{mean('saving_vs_gpt5_high'):.0f}% | {mean('saving_vs_gpt5_mini'):.0f}% |")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(markdown(rows()))
