"""Write a small sample of the dataset (latest snapshot, all lengths) for quick tests
and for uploading to chat assistants.

Usage: python scripts/make_sample.py master_environmental_dataset.csv data/sample_latest_snapshot.csv
"""
import sys

import pandas as pd

src, dst = sys.argv[1], sys.argv[2]
df = pd.read_csv(src, low_memory=False)
dates = pd.to_datetime(df["SnapshotDate"], format="%m/%d/%Y")
sample = df[dates == dates.max()]
sample.to_csv(dst, index=False)
print(f"{len(sample)} rows x {sample.shape[1]} cols -> {dst}")
