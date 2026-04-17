"""Paradigm schemas table definition (Agent semantic discovery)."""

import pyarrow as pa

PARADIGM_SCHEMAS_SCHEMA = pa.schema([
    ("paradigm", pa.string()),
    ("field_name", pa.string()),
    ("field_type", pa.string()),
    ("description", pa.string()),
])

TABLE_NAME = "paradigm_schemas"
PARTITION_COLUMNS: tuple[str, ...] = ()
SORT_COLUMNS: tuple[str, ...] = ("paradigm",)
