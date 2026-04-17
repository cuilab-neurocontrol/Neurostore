"""Units table schema definition."""

import pyarrow as pa

UNITS_SCHEMA = pa.schema([
    ("unit_id", pa.int64()),
    ("session_id", pa.string()),
    ("channel_id", pa.int32()),
    ("brain_region", pa.string()),
    ("metadata", pa.string()),
])

TABLE_NAME = "units"
PARTITION_COLUMNS: tuple[str, ...] = ("session_id",)
SORT_COLUMNS: tuple[str, ...] = ("unit_id",)
