"""The model catalog: one row per model × host × output length for one snapshot date.

The engine only ever reads this table. It is small (~170 rows), so every query is instant.
"""
from __future__ import annotations

import functools

import pandas as pd

from mindshift.data import AAII, ENERGY, load_dataset, snapshot

TASK_BENCHMARKS: dict[str, list[str]] = {
    "code": ["LiveCodeBench (Coding)", "SciCode (Coding)"],
    "math": ["AIME 2025 (Competition Math)"],
    "long_documents": ["AA-LCR (Long Context Reasoning)"],
    "instructions": ["IFBench (Instruction Following)"],
    "agent_tools": ["Terminal-Bench Hard (Agentic Coding & Terminal Use)", "𝜏²-Bench Telecom (Agentic Tool Use)"],
    "general": [AAII],
}
LENGTHS = {"short": "Short", "medium": "Medium", "long": "Long"}
_LENGTH_ORDER = ["Short", "Medium", "Long"]


def parse_context(value) -> int | None:
    """'400k' -> 400_000, '1m' -> 1_000_000, missing -> None."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip().lower()
    factor = {"k": 1_000, "m": 1_000_000}.get(text[-1:], 1)
    number = text[:-1] if factor != 1 else text
    try:
        return int(float(number) * factor)
    except ValueError:
        return None


def _build(df: pd.DataFrame, date) -> pd.DataFrame:
    parts = [snapshot(df, date, length) for length in _LENGTH_ORDER]
    cat = pd.concat([p for p in parts if not p.empty], ignore_index=True)
    cat["length"] = cat["length"].astype(str)
    cat = (cat.sort_values(ENERGY)
              .drop_duplicates(["Model", "Host", "length"], keep="first")
              .reset_index(drop=True))
    cat["context_tokens"] = cat["ContextWindow"].map(parse_context)
    cat["tokens"] = cat["Query Length"]
    cat["legacy"] = cat[AAII].isna()
    for task, columns in TASK_BENCHMARKS.items():
        cat[f"score_{task}"] = cat[columns].mean(axis=1, skipna=True)
    return cat


@functools.lru_cache(maxsize=1)
def dataset() -> pd.DataFrame:
    """The full cleaned dataset, loaded once per process."""
    return load_dataset()


@functools.lru_cache(maxsize=512)
def _cached(date) -> pd.DataFrame:
    return _build(dataset(), date)


def snapshot_dates() -> list[pd.Timestamp]:
    return sorted(dataset()["date"].unique())


def load_catalog(date: str | None = None, df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Catalog for ``date`` (latest when None). Pass ``df`` to build from another frame (not cached)."""
    if df is not None:
        return _build(df, date)
    return _cached(None if date is None else str(pd.Timestamp(date).date()))


def row_for(cat: pd.DataFrame, model: str, length: str) -> pd.Series:
    """The model's row at ``length`` ('short'/'medium'/'long'), or at the nearest available length."""
    rows = cat[cat["Model"] == model]
    if rows.empty:
        raise KeyError(model)
    wanted = _LENGTH_ORDER.index(LENGTHS.get(length, length))
    available = rows["length"].map(_LENGTH_ORDER.index)
    return rows.loc[(available - wanted).abs().sort_values(kind="stable").index[0]]
