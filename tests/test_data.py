import pandas as pd
import pytest

from mindshift.data import (
    AAII, ENERGY, FULL_CSV, SAMPLE_CSV, _to_number, load_dataset, snapshot,
)


def test_to_number_handles_percent_and_missing():
    out = _to_number(pd.Series(["84%", "--", "12.5", None], dtype=object))
    assert out.iloc[0] == 84.0
    assert pd.isna(out.iloc[1])
    assert out.iloc[2] == 12.5
    assert pd.isna(out.iloc[3])


def test_sample_loads_clean():
    df = load_dataset(SAMPLE_CSV)
    assert len(df) == 165
    assert pd.api.types.is_datetime64_any_dtype(df["date"])
    assert pd.api.types.is_float_dtype(df["GPQA Diamond (Scientific Reasoning)"])
    assert pd.api.types.is_numeric_dtype(df["MedianTokens/s"])
    assert (df[ENERGY] > 0).all()
    assert set(df["index_era"]) == {"2026+"}
    assert df["aaii_pct"].dropna().between(0, 100).all()


def test_snapshot_defaults_to_latest_medium():
    snap = snapshot(load_dataset(SAMPLE_CSV))
    assert set(snap["length"]) == {"Medium"}
    assert snap["date"].nunique() == 1


@pytest.mark.skipif(not FULL_CSV.exists(), reason="full dataset not present")
def test_full_dataset_shape_and_rebase():
    df = load_dataset(FULL_CSV)
    assert len(df) == 59_926
    assert df["date"].nunique() == 402
    gpt5 = df[(df["Model"] == "GPT-5 (high)") & (df["length"] == "Long")]
    before = gpt5[gpt5["index_era"] == "2025"][AAII].max()
    after = gpt5[gpt5["index_era"] == "2026+"][AAII].max()
    assert before > 60 and after < 50  # the rebase is real; never mix eras raw
