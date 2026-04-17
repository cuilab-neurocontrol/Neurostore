"""Events table schema definition (optional)."""

import pyarrow as pa

EVENTS_SCHEMA = pa.schema([
    ("event_id", pa.string()),
    ("session_id", pa.string()),
    ("timestamp", pa.float64()),
    ("event_type", pa.string()),
    ("metadata", pa.string()),
])

TABLE_NAME = "events"
PARTITION_COLUMNS: tuple[str, ...] = ("session_id",)
SORT_COLUMNS: tuple[str, ...] = ("timestamp",)
