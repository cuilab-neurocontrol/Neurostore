"""Markers table schema definition."""

import pyarrow as pa

MARKERS_SCHEMA = pa.schema([
    ("marker_id", pa.string()),
    ("session_id", pa.string()),
    ("timestamp", pa.float64()),
    ("marker_type", pa.string()),
    ("metadata", pa.string()),
])

TABLE_NAME = "markers"
PARTITION_COLUMNS: tuple[str, ...] = ("session_id",)
SORT_COLUMNS: tuple[str, ...] = ("timestamp",)
