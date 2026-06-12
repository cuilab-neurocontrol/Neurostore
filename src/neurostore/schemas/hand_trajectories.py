"""Hand trajectories table schema definition."""

import pyarrow as pa

HAND_TRAJECTORIES_SCHEMA = pa.schema([
    ("session_id", pa.string()),
    ("timestamp", pa.float64()),
    ("x", pa.float64()),
    ("y", pa.float64()),
    ("z", pa.float64()),
])

TABLE_NAME = "hand_trajectories"
PARTITION_COLUMNS: tuple[str, ...] = ("session_id",)
SORT_COLUMNS: tuple[str, ...] = ("timestamp",)
