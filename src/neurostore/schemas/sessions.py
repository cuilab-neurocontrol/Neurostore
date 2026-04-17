"""Sessions table schema definition."""

import pyarrow as pa

SESSIONS_SCHEMA = pa.schema([
    ("session_id", pa.string()),
    ("subject", pa.string()),
    ("date", pa.timestamp("us")),
    ("paradigm", pa.string()),
    ("n_channels", pa.int32()),
    ("duration", pa.float64()),
    ("source_nwb", pa.string()),
    ("has_trials", pa.bool_()),
    ("metadata", pa.string()),
])

TABLE_NAME = "sessions"
PARTITION_COLUMNS: tuple[str, ...] = ()
SORT_COLUMNS: tuple[str, ...] = ("date",)
