"""Spikes table schema definition."""

import pyarrow as pa

SPIKES_SCHEMA = pa.schema([
    ("session_id", pa.string()),
    ("unit_id", pa.int64()),
    ("timestamp", pa.float64()),
])

TABLE_NAME = "spikes"
PARTITION_COLUMNS: tuple[str, ...] = ("session_id",)
SORT_COLUMNS: tuple[str, ...] = ("unit_id", "timestamp")
