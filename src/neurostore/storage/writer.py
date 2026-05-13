"""Delta Lake write operations."""

import os

import pyarrow as pa
from deltalake import DeltaTable, write_deltalake

from neurostore.schemas.registry import INGESTION_ORDER, TABLE_REGISTRY, get_table_config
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

def copy_sessions(
    source_config: StorageConfig,
    dest_config: StorageConfig,
    session_ids: list[str],
    overwrite: bool = False,
) -> None:
    """Copy all data for the given sessions to a new storage location.

    Rows matching ``session_id`` are copied across every session-scoped table,
    along with the ``paradigm_schemas`` entries for paradigms used by those
    sessions.

    If the destination is empty (no ``sessions`` table yet), every registered
    table is created with its full schema so the destination is a standalone
    neurostore database immediately after the copy. If the destination already
    holds data, existing tables are reused; missing tables are still created
    on demand by ``append_to_table``. The ``sessions`` table is written last
    to preserve the ingestion-order completion-marker contract.

    Args:
        source_config: Storage that already contains the sessions.
        dest_config: Storage to copy the data into. Created if absent.
        session_ids: Session IDs to copy. Must be non-empty.
        overwrite: If True, replace any of these sessions that already exist
            in the destination. If False, raise FileExistsError on overlap.

    Raises:
        ValueError: ``session_ids`` is empty, or source and destination point
            at the same base path.
        FileNotFoundError: The source sessions table is missing, or any of
            ``session_ids`` is not present in the source.
        FileExistsError: A target session already exists in destination and
            ``overwrite`` is False.
    """
    def _filter_new_paradigm_rows(
        dest_config: StorageConfig, new_rows: pa.Table
    ) -> pa.Table:
        """Return rows from ``new_rows`` whose (paradigm, field_name) is not yet
        present in the destination paradigm_schemas table."""
        dest_path = dest_config.table_path("paradigm_schemas")
        if not DeltaTable.is_deltatable(dest_path):
            return new_rows

        existing = DeltaTable(dest_path).to_pyarrow_table(
            columns=["paradigm", "field_name"],
        )
        if existing.num_rows == 0:
            return new_rows

        existing_pairs = set(
            zip(
                existing.column("paradigm").to_pylist(),
                existing.column("field_name").to_pylist(),
            )
        )
        mask = [
            (p, f) not in existing_pairs
            for p, f in zip(
                new_rows.column("paradigm").to_pylist(),
                new_rows.column("field_name").to_pylist(),
            )
        ]
        return new_rows.filter(pa.array(mask))

    if not session_ids:
        raise ValueError("session_ids must not be empty")

    if os.path.normpath(source_config.base_path) == os.path.normpath(
        dest_config.base_path
    ):
        raise ValueError("source and destination base paths must differ")

    sessions_path = source_config.table_path("sessions")
    if not DeltaTable.is_deltatable(sessions_path):
        raise FileNotFoundError(f"Sessions table does not exist at {sessions_path}")

    requested = list(dict.fromkeys(session_ids))

    source_sessions = DeltaTable(sessions_path).to_pyarrow_table(
        columns=["session_id", "paradigm"],
        filters=[("session_id", "in", requested)],
    )
    found = set(source_sessions.column("session_id").to_pylist())
    missing = [sid for sid in requested if sid not in found]
    if missing:
        raise FileNotFoundError(f"Sessions not found in source: {missing}")

    paradigms = sorted(
        {p for p in source_sessions.column("paradigm").to_pylist() if p is not None}
    )

    if (not os.path.isdir(dest_config.base_path)) or (not DeltaTable.is_deltatable(dest_config.table_path("sessions"))):
        create_all_tables(dest_config)
    else:
        dest_sessions_path = dest_config.table_path("sessions")
        existing_dest = DeltaTable(dest_sessions_path).to_pyarrow_table(
            columns=["session_id"],
            filters=[("session_id", "in", requested)],
        )
        already_there = sorted(set(existing_dest.column("session_id").to_pylist()))
        if already_there and not overwrite:
            raise FileExistsError(
                f"Sessions already in destination: {already_there}; "
                f"pass overwrite=True to replace."
            )
        for sid in already_there:
            delete_session(dest_config, sid)

    for table_name in INGESTION_ORDER:
        source_table_path = source_config.table_path(table_name)
        if not DeltaTable.is_deltatable(source_table_path):
            continue

        table_config = get_table_config(table_name)
        column_names = [f.name for f in table_config.schema]

        if "session_id" in column_names:
            filters = [("session_id", "in", requested)]
        elif table_name == "paradigm_schemas":
            if not paradigms:
                continue
            filters = [("paradigm", "in", paradigms)]
        else:
            continue

        data = DeltaTable(source_table_path).to_pyarrow_table(filters=filters)
        if data.num_rows == 0:
            continue

        if table_name == "paradigm_schemas":
            data = _filter_new_paradigm_rows(dest_config, data)
            if data.num_rows == 0:
                continue

        append_to_table(dest_config, table_name, data)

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
