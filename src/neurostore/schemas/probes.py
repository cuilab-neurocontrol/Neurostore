"""Probes table schema definition."""

import pyarrow as pa

PROBES_SCHEMA = pa.schema([
    ("probe_id", pa.string()),
    ("session_id", pa.string()),
    ("manufacturer", pa.string()),
    ("model_name", pa.string()),
    ("serial_number", pa.string()),
    ("ndim", pa.int32()),
    ("si_units", pa.string()),
    ("n_shanks", pa.int32()),
    ("metadata", pa.string()),
])

TABLE_NAME = "probes"
PARTITION_COLUMNS: tuple[str, ...] = ("session_id",)
SORT_COLUMNS: tuple[str, ...] = ()
