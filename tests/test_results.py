import pytest

from mindshift.data import FULL_CSV

pytestmark = pytest.mark.skipif(not FULL_CSV.exists(), reason="needs the full dataset")


def test_results_rows_cover_eval_set_with_no_violation():
    import sys
    sys.path.insert(0, "scripts")
    from results_table import rows
    table = rows()
    assert len(table) == 10
    assert all(r["below_threshold"] == 0 for r in table)
    assert all(r["saving_vs_gpt5_high"] > 0 for r in table)


def test_results_separate_model_choice_from_say_less():
    import sys
    sys.path.insert(0, "scripts")
    from results_table import rows
    for r in rows():
        assert r["saving_vs_best_single_same_lengths"] <= r["saving_vs_best_single"] + 1e-9
