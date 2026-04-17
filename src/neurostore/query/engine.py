"""DuckDB query engine with Delta Lake integration."""

import duckdb
import numpy as np
import polars as pl

from neurostore.schemas.registry import TABLE_REGISTRY
from neurostore.storage.config import StorageConfig


class QueryEngine:
    """DuckDB-based query engine for neurostore Delta Lake tables.

    Each instance creates its own DuckDB connection (embedded, no server).
    Multiple instances can read the same Delta Lake data concurrently.
    """

    def __init__(self, config: StorageConfig) -> None:
        self._config = config
        self._conn = duckdb.connect()
        self._delta_available = self._try_load_delta()
        if self._delta_available:
            self._register_tables()

    def _try_load_delta(self) -> bool:
        """Try to install and load the delta extension. Returns False if unavailable."""
        try:
            self._conn.install_extension("delta")
            self._conn.load_extension("delta")
            return True
        except Exception:
            try:
                # Extension might already be installed locally
                self._conn.load_extension("delta")
                return True
            except Exception:
                return False

    def _register_tables(self) -> None:
        """Register all Delta Lake tables as DuckDB views."""
        for table_name in TABLE_REGISTRY:
            table_path = self._config.table_path(table_name)
            try:
                self._conn.execute(
                    f"CREATE OR REPLACE VIEW {table_name} AS "
                    f"SELECT * FROM delta_scan('{table_path}')"
                )
            except duckdb.IOException:
                # Table may not exist yet, skip
                pass

    def sql(self, query: str) -> pl.DataFrame:
        """Execute a SQL query and return results as Polars DataFrame.

        Args:
            query: SQL query string.

        Returns:
            Polars DataFrame with query results.
        """
        result = self._conn.execute(query)
        return result.pl()

    def sql_to_numpy(self, query: str) -> dict[str, np.ndarray]:
        """Execute a SQL query and return results as dict of numpy arrays.

        Args:
            query: SQL query string.

        Returns:
            Dict mapping column names to numpy arrays.
        """
        result = self._conn.execute(query)
        return result.fetchnumpy()

    def get_spikes_by_trial(
        self,
        session_id: str,
        trial_id: str,
        unit_ids: list[int] | None = None,
    ) -> dict[str, np.ndarray]:
        """Get spikes within a specific trial's time window.

        Args:
            session_id: Session identifier.
            trial_id: Trial identifier.
            unit_ids: Optional list of unit IDs to filter.

        Returns:
            Dict with 'unit_id' and 'timestamp' numpy arrays.
        """
        unit_filter = ""
        if unit_ids is not None:
            unit_list = ", ".join(str(u) for u in unit_ids)
            unit_filter = f"AND s.unit_id IN ({unit_list})"

        query = f"""
            SELECT s.unit_id, s.timestamp
            FROM spikes s
            JOIN trials t
              ON s.session_id = t.session_id
              AND s.timestamp BETWEEN t.start_time AND t.end_time
            WHERE s.session_id = '{session_id}'
              AND t.trial_id = '{trial_id}'
              {unit_filter}
            ORDER BY s.unit_id, s.timestamp
        """
        return self.sql_to_numpy(query)

    def get_spikes_by_marker(
        self,
        session_id: str,
        marker_type: str,
        window_before: float = 0.5,
        window_after: float = 0.5,
        unit_ids: list[int] | None = None,
    ) -> dict[str, np.ndarray]:
        """Get spikes around event markers.

        Args:
            session_id: Session identifier.
            marker_type: Type of marker to align to.
            window_before: Seconds before marker.
            window_after: Seconds after marker.
            unit_ids: Optional list of unit IDs to filter.

        Returns:
            Dict with 'unit_id', 'timestamp', and 'marker_timestamp' arrays.
        """
        unit_filter = ""
        if unit_ids is not None:
            unit_list = ", ".join(str(u) for u in unit_ids)
            unit_filter = f"AND s.unit_id IN ({unit_list})"

        query = f"""
            SELECT s.unit_id, s.timestamp, m.timestamp as marker_timestamp
            FROM spikes s
            JOIN markers m
              ON s.session_id = m.session_id
              AND s.timestamp BETWEEN (m.timestamp - {window_before})
                                  AND (m.timestamp + {window_after})
            WHERE s.session_id = '{session_id}'
              AND m.marker_type = '{marker_type}'
              {unit_filter}
            ORDER BY m.timestamp, s.unit_id, s.timestamp
        """
        return self.sql_to_numpy(query)

    def close(self) -> None:
        """Close the DuckDB connection."""
        self._conn.close()

    def __enter__(self) -> "QueryEngine":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
