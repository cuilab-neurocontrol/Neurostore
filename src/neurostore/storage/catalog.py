"""Neuralink datarepo-inspired catalog for browsing neurostore data."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import polars as pl
import pyarrow as pa

from neurostore.schemas.hand_trajectories import HAND_TRAJECTORIES_SCHEMA
from neurostore.storage.config import StorageConfig
from neurostore.storage.reader import read_table, read_table_as_polars


@dataclass(frozen=True)
class SpikeSlice:
    """Immutable result of a spike slicing operation."""

    unit_ids: np.ndarray
    timestamps: np.ndarray
    session_id: str
    time_range: tuple[float, float]


class Catalog:
    """Read-only catalog for browsing and querying neurostore data.

    Inspired by Neuralink datarepo's catalog pattern.
    All methods return new immutable objects.
    """

    def __init__(self, config: StorageConfig) -> None:
        self._config = config

    def sessions(
        self,
        subject: str | None = None,
        paradigm: str | None = None,
    ) -> pl.DataFrame:
        """Browse recording sessions."""
        filters = _build_filters(subject=subject, paradigm=paradigm)
        return read_table_as_polars(self._config, "sessions", filters=filters or None)

    def units(
        self,
        session_id: str | None = None,
        brain_region: str | None = None,
    ) -> pl.DataFrame:
        """Browse sorted units."""
        filters = _build_filters(session_id=session_id, brain_region=brain_region)
        return read_table_as_polars(self._config, "units", filters=filters or None)

    def trials(
        self,
        session_id: str | None = None,
        paradigm: str | None = None,
    ) -> pl.DataFrame:
        """Browse trials."""
        filters = _build_filters(session_id=session_id, paradigm=paradigm)
        return read_table_as_polars(self._config, "trials", filters=filters or None)

    def markers(self, session_id: str) -> pl.DataFrame:
        """Get all markers for a session."""
        return read_table_as_polars(
            self._config, "markers", filters=[("session_id", "=", session_id)]
        )

    def channels(self, session_id: str) -> pl.DataFrame:
        """Get all channels for a session with probe geometry."""
        return read_table_as_polars(
            self._config, "channels", filters=[("session_id", "=", session_id)]
        )

    def probes(self, session_id: str) -> pl.DataFrame:
        """Get all probes for a session."""
        return read_table_as_polars(
            self._config, "probes", filters=[("session_id", "=", session_id)]
        )

    def hand_trajectories(self, session_id: str) -> pl.DataFrame:
        """Get Vicon hand trajectories for a session.

        Returns an empty DataFrame when the session has no hand trajectory data
        or the optional hand_trajectories table has not been created yet.
        """
        try:
            return read_table_as_polars(
                self._config,
                "hand_trajectories",
                filters=[("session_id", "=", session_id)],
            )
        except FileNotFoundError:
            return _empty_polars_from_schema(HAND_TRAJECTORIES_SCHEMA)

    def paradigm_schemas(self, paradigm: str | None = None) -> pl.DataFrame:
        """Browse paradigm schema definitions (Agent discovery)."""
        filters = _build_filters(paradigm=paradigm)
        return read_table_as_polars(
            self._config, "paradigm_schemas", filters=filters or None
        )

    def get_spikes(
        self,
        session_id: str,
        unit_ids: list[int] | None = None,
        t_start: float | None = None,
        t_end: float | None = None,
    ) -> SpikeSlice:
        """Get spike timestamps for specified units and time range.

        Returns a SpikeSlice with numpy arrays for zero-copy downstream use.
        """
        filters: list[tuple[str, str, Any]] = [("session_id", "=", session_id)]

        if t_start is not None:
            filters.append(("timestamp", ">=", t_start))
        if t_end is not None:
            filters.append(("timestamp", "<=", t_end))

        arrow_table = read_table(self._config, "spikes", filters=filters)

        if unit_ids is not None:
            import pyarrow as pa
            import pyarrow.compute as pc

            unit_filter = pc.is_in(arrow_table.column("unit_id"), value_set=pa.array(unit_ids, type=pa.int64()))
            arrow_table = arrow_table.filter(unit_filter)

        actual_t_start = t_start if t_start is not None else 0.0
        actual_t_end = t_end if t_end is not None else float("inf")

        return SpikeSlice(
            unit_ids=arrow_table.column("unit_id").to_numpy(),
            timestamps=arrow_table.column("timestamp").to_numpy(),
            session_id=session_id,
            time_range=(actual_t_start, actual_t_end),
        )


def _build_filters(**kwargs: Any) -> list[tuple[str, str, Any]]:
    """Build filter tuples from keyword arguments, skipping None values."""
    return [(key, "=", value) for key, value in kwargs.items() if value is not None]


def _empty_polars_from_schema(schema: pa.Schema) -> pl.DataFrame:
    """Build an empty Polars DataFrame preserving a PyArrow schema."""
    return pl.from_arrow(schema.empty_table())
