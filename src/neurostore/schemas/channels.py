"""Channels table schema definition (based on probeinterface)."""

import pyarrow as pa

CHANNELS_SCHEMA = pa.schema([
    ("channel_id", pa.int32()),
    ("session_id", pa.string()),
    ("probe_id", pa.string()),
    ("shank_id", pa.string()),
    ("contact_id", pa.string()),
    ("x", pa.float64()),
    ("y", pa.float64()),
    ("z", pa.float64()),
    ("brain_region", pa.string()),
    ("metadata", pa.string()),
])

TABLE_NAME = "channels"
PARTITION_COLUMNS: tuple[str, ...] = ("session_id",)
SORT_COLUMNS: tuple[str, ...] = ("channel_id",)
