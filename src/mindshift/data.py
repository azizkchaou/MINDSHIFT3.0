"""Load master_environmental_dataset.csv into a clean, analysis-ready DataFrame.

Everything that is awkward about the raw file is fixed here, once, so the rest of
the project (and every teammate or assistant) can trust the columns:

* ``SnapshotDate`` "M/D/YYYY" text  -> ``date`` (datetime64)
* benchmark scores "84%" / "--"     -> floats on a 0-100 scale / NaN
* tokens/s columns stored as text   -> floats
* Intelligence Index rebased on 2026-01-07 -> ``index_era`` + ``aaii_pct``
  (percentile of the model within its own snapshot, comparable across eras)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
FULL_CSV = REPO_ROOT / "master_environmental_dataset.csv"
SAMPLE_CSV = REPO_ROOT / "data" / "sample_latest_snapshot.csv"

# First snapshot on the new Artificial Analysis Intelligence Index scale.
INDEX_REBASE_DATE = pd.Timestamp("2026-01-07")

AAII = "Artificial Analysis Intelligence Index"
ENERGY = "Mean Combined Energy (Wh)"
CARBON = "Mean Combined Carbon (gCO2e)"
WATER = "Mean Combined Water (Site & Source, mL)"
LENGTH_ORDER = ["Short", "Medium", "Long", "Extra Long"]

TEXT_COLUMNS = {
    "SnapshotDate", "Model", "API ID", "Company", "Size",
    "Hardware", "Host", "length", "ContextWindow",
}


def _to_number(series: pd.Series) -> pd.Series:
    """'84%' -> 84.0, '--' / '' -> NaN, numbers stay numbers."""
    # pandas 2 reads text as `object`, pandas 3 as `str`: test for numeric instead.
    if pd.api.types.is_numeric_dtype(series):
        return series
    cleaned = series.astype(str).str.strip().str.rstrip("%").str.replace(",", "", regex=False)
    cleaned = cleaned.where(~cleaned.isin(["--", "nan", "None", ""]))
    return pd.to_numeric(cleaned, errors="coerce")


def load_dataset(path: str | Path | None = None) -> pd.DataFrame:
    """Return the cleaned dataset.

    ``path`` defaults to the full CSV at the repo root, or the committed sample in
    ``data/`` when the full file isn't there (e.g. in CI).
    """
    if path is None:
        path = FULL_CSV if FULL_CSV.exists() else SAMPLE_CSV
    df = pd.read_csv(path, low_memory=False)

    for col in df.columns:
        if col not in TEXT_COLUMNS:
            df[col] = _to_number(df[col])

    df.insert(0, "date", pd.to_datetime(df["SnapshotDate"], format="%m/%d/%Y"))
    df["length"] = pd.Categorical(df["length"], categories=LENGTH_ORDER, ordered=True)
    df["index_era"] = np.where(df["date"] >= INDEX_REBASE_DATE, "2026+", "2025")
    # Percentile rank of the model's index within its snapshot × length: comparable across eras.
    df["aaii_pct"] = df.groupby(["date", "length"], observed=True)[AAII].rank(pct=True) * 100
    return df


def snapshot(df: pd.DataFrame, date: str | pd.Timestamp | None = None, length: str = "Medium") -> pd.DataFrame:
    """Rows of one snapshot date (latest by default) and one output-length category."""
    sub = df[df["length"] == length]
    when = sub["date"].max() if date is None else pd.Timestamp(date)
    return sub[sub["date"] == when].reset_index(drop=True)
