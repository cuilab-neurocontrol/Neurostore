"""Trials table schema definition."""

import pyarrow as pa

TRIALS_SCHEMA = pa.schema([
    ("trial_id", pa.string()),
    ("session_id", pa.string()),
    ("start_time", pa.float64()),
    ("end_time", pa.float64()),
    ("paradigm", pa.string()),
    ("params", pa.string()),
])

TABLE_NAME = "trials"
PARTITION_COLUMNS: tuple[str, ...] = ("session_id",)
SORT_COLUMNS: tuple[str, ...] = ("start_time",)
