"""Behavioral time series table schema definition."""

import pyarrow as pa

BEHAVIOR_SCHEMA = pa.schema([
    ("session_id", pa.string()),
    ("timestamp", pa.float64()),
    ("group_name", pa.string()),       # 'pos', 'coeff', 'state', 'trial', 'frame'
    ("series_name", pa.string()),      # 'pos', 'vel', 'target pos', 'FrameInfoTable', ...
    ("values", pa.list_(pa.float64())),  # numeric data: [x, y] or [v1, v2, ...]
    ("values_json", pa.string()),      # JSON data: frame info, trial info, etc.
])

TABLE_NAME = "behavior"
PARTITION_COLUMNS: tuple[str, ...] = ("session_id",)
SORT_COLUMNS: tuple[str, ...] = ("group_name", "series_name", "timestamp")
