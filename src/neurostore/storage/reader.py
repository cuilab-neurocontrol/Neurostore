"""Delta Lake read operations."""

from typing import Any

import numpy as np
import polars as pl
import pyarrow as pa
from deltalake import DeltaTable

from neurostore.schemas.registry import get_table_config
from neurostore.storage.config import StorageConfig


def read_table(
    config: StorageConfig,
    table_name: str,
    columns: list[str] | None = None,
    filters: list[tuple[str, str, Any]] | None = None,
) -> pa.Table:
    """Read a Delta Lake table as a PyArrow Table.

    Args:
        config: Storage configuration.
        table_name: Name of the table to read.
        columns: Optional list of columns to select.
        filters: Optional list of (column, op, value) filter tuples.

    Returns:
        PyArrow Table with the requested data.

    Raises:
        KeyError: If table_name is not in the registry.
        FileNotFoundError: If the table does not exist.
    """
    get_table_config(table_name)
    table_path = config.table_path(table_name)

    if not DeltaTable.is_deltatable(table_path):
        raise FileNotFoundError(f"Table '{table_name}' does not exist at {table_path}")

    dt = DeltaTable(table_path)
    return dt.to_pyarrow_table(columns=columns, filters=filters)


def read_table_as_polars(
    config: StorageConfig,
    table_name: str,
    columns: list[str] | None = None,
    filters: list[tuple[str, str, Any]] | None = None,
) -> pl.DataFrame:
    """Read a Delta Lake table as a Polars DataFrame.

    Args:
        config: Storage configuration.
        table_name: Name of the table to read.
        columns: Optional list of columns to select.
        filters: Optional list of (column, op, value) filter tuples.

    Returns:
        Polars DataFrame with the requested data.
    """
    arrow_table = read_table(config, table_name, columns=columns, filters=filters)
    return pl.from_arrow(arrow_table)


def read_column_as_numpy(
    config: StorageConfig,
    table_name: str,
    column: str,
    filters: list[tuple[str, str, Any]] | None = None,
) -> np.ndarray:
    """Read a single column from a Delta Lake table as a numpy array.

    Args:
        config: Storage configuration.
        table_name: Name of the table to read.
        column: Column name to extract.
        filters: Optional list of (column, op, value) filter tuples.

    Returns:
        Numpy array of the column values.
    """
    arrow_table = read_table(config, table_name, columns=[column], filters=filters)
    return arrow_table.column(column).to_numpy()
