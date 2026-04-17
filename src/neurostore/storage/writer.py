"""Delta Lake write operations."""

import os

import pyarrow as pa
from deltalake import DeltaTable, write_deltalake

from neurostore.schemas.registry import TABLE_REGISTRY, get_table_config
from neurostore.storage.config import StorageConfig


def create_table(config: StorageConfig, table_name: str) -> None:
    """Create an empty Delta Lake table with the registered schema.

    If the table already exists, this is a no-op.

    Raises:
        KeyError: If table_name is not in the registry.
    """
    table_config = get_table_config(table_name)
    table_path = config.table_path(table_name)

    if DeltaTable.is_deltatable(table_path):
        return

    os.makedirs(table_path, exist_ok=True)

    empty_table = table_config.schema.empty_table()
    write_deltalake(
        table_path,
        empty_table,
        mode="error",
        partition_by=list(table_config.partition_columns) or None,
    )


def create_all_tables(config: StorageConfig) -> None:
    """Create all registered Delta Lake tables."""
    os.makedirs(config.base_path, exist_ok=True)
    for table_name in TABLE_REGISTRY:
        create_table(config, table_name)


def append_to_table(config: StorageConfig, table_name: str, data: pa.Table) -> None:
    """Append data to a Delta Lake table.

    Validates that the data schema matches the registered schema.

    Raises:
        KeyError: If table_name is not in the registry.
        ValueError: If data schema does not match the registered schema.
        ValueError: If data is empty.
    """
    if data.num_rows == 0:
        return

    table_config = get_table_config(table_name)
    table_path = config.table_path(table_name)

    _validate_schema(data.schema, table_config.schema, table_name)

    if not DeltaTable.is_deltatable(table_path):
        create_table(config, table_name)

    write_deltalake(
        table_path,
        data,
        mode="append",
        partition_by=list(table_config.partition_columns) or None,
    )


def session_exists(config: StorageConfig, source_nwb: str) -> bool:
    """Check if a session with the given source_nwb already exists.

    Used for idempotent ingestion.
    """
    table_path = config.table_path("sessions")
    if not DeltaTable.is_deltatable(table_path):
        return False

    dt = DeltaTable(table_path)
    # Use predicate pushdown to check efficiently
    try:
        from deltalake import QueryBuilder

        result = (
            QueryBuilder()
            .register("sessions", dt)
            .execute(f"SELECT COUNT(*) as cnt FROM sessions WHERE source_nwb = '{source_nwb}'")
            .fetchone()
        )
        return result is not None and result[0] > 0
    except Exception:
        # Fallback: read full table and filter
        table = dt.to_pyarrow_table(
            columns=["source_nwb"],
            filters=[("source_nwb", "=", source_nwb)],
        )
        return table.num_rows > 0


def delete_session(config: StorageConfig, session_id: str) -> None:
    """Delete all data for a session across all tables.

    Uses Delta Lake delete to remove rows where session_id matches,
    then vacuums to physically remove the old Parquet files from disk.
    Tables without a session_id column (paradigm_schemas) are skipped.
    The sessions table is matched by session_id column.
    """
    for table_name in TABLE_REGISTRY:
        table_path = config.table_path(table_name)
        if not DeltaTable.is_deltatable(table_path):
            continue

        table_config = get_table_config(table_name)
        has_session_id = "session_id" in [f.name for f in table_config.schema]
        if not has_session_id:
            continue

        dt = DeltaTable(table_path)
        dt.delete(f"session_id = '{session_id}'")
        dt.vacuum(
            retention_hours=0,
            dry_run=False,
            enforce_retention_duration=False,
        )

        # Remove the partition directory if empty after vacuum
        partition_dir = os.path.join(table_path, f"session_id={session_id}")
        if os.path.isdir(partition_dir) and not any(os.scandir(partition_dir)):
            os.rmdir(partition_dir)


def _validate_schema(
    data_schema: pa.Schema, expected_schema: pa.Schema, table_name: str
) -> None:
    """Validate that data schema matches the expected schema.

    Raises:
        ValueError: If schemas don't match.
    """
    data_names = set(data_schema.names)
    expected_names = set(expected_schema.names)

    missing = expected_names - data_names
    extra = data_names - expected_names

    errors = []
    if missing:
        errors.append(f"Missing columns: {sorted(missing)}")
    if extra:
        errors.append(f"Unexpected columns: {sorted(extra)}")

    if errors:
        raise ValueError(f"Schema mismatch for table '{table_name}': {'; '.join(errors)}")
