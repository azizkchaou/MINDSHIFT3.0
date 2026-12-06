import pandas as pd

from mindshift.catalog import parse_context, row_for


def test_parse_context():
    assert parse_context("400k") == 400_000
    assert parse_context("1m") == 1_000_000
    assert parse_context(float("nan")) is None


def test_catalog_one_row_per_model_host_length(sample_cat):
    assert not sample_cat.duplicated(["Model", "Host", "length"]).any()


def test_score_columns(sample_cat):
    assert {"score_code", "score_general", "context_tokens", "tokens", "legacy"} <= set(sample_cat.columns)


def test_row_for_falls_back_to_nearest_length():
    cat = pd.DataFrame({"Model": ["M", "M"], "Host": ["H", "H"], "length": ["Short", "Medium"], "x": [1, 2]})
    assert row_for(cat, "M", "long")["length"] == "Medium"
    assert row_for(cat, "M", "short")["length"] == "Short"
