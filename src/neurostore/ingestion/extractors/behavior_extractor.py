"""Extract behavioral time series from NWB file."""

import json

import numpy as np
import pyarrow as pa
from pynwb import NWBFile
from pynwb.behavior import BehavioralTimeSeries, BehavioralEvents

from neurostore.schemas.behavior import BEHAVIOR_SCHEMA


def extract_behavior(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract behavioral time series from NWB processing modules.

    Handles both numeric data (pos, vel, state) and JSON data (frame info, trial info).
    Returns an Arrow table matching BEHAVIOR_SCHEMA.
    """
    all_tables = []

    for mod_name, mod in nwb.processing.items():
        for container_name, container in mod.data_interfaces.items():
            if isinstance(container, BehavioralTimeSeries):
                for ts_name, ts in container.time_series.items():
                    table = _extract_single_series(
                        session_id, container_name, ts_name, ts
                    )
                    if table.num_rows > 0:
                        all_tables.append(table)

            elif isinstance(container, BehavioralEvents):
                # Numeric markers are handled by marker_extractor.
                # But BehavioralEvents may also contain non-numeric time series
                # (e.g. BehaviorLabels, TrialInfoTable) — extract those here.
                for ts_name, ts in container.time_series.items():
                    if ts.data.dtype.kind in ("U", "S", "O"):
                        # String/object data → behavior table as JSON
                        table = _extract_single_series(
                            session_id, container_name, ts_name, ts
                        )
                        if table.num_rows > 0:
                            all_tables.append(table)

            elif hasattr(container, "data") and hasattr(container, "timestamps"):
                # Generic TimeSeries (e.g. from continuous_behavior_manual.nwb)
                table = _extract_single_series(
                    session_id, mod_name, type(container).__name__, container
                )
                if table.num_rows > 0:
                    all_tables.append(table)

    if not all_tables:
        return BEHAVIOR_SCHEMA.empty_table()

    return pa.concat_tables(all_tables)


def _extract_single_series(
    session_id: str,
    group_name: str,
    series_name: str,
    ts: object,
) -> pa.Table:
    """Extract a single time series into rows.

    Numeric data goes to `values`, JSON/string data goes to `values_json`.
    """
    raw_data = ts.data[:]
    n_samples = len(raw_data) if hasattr(raw_data, "__len__") else 0

    if n_samples == 0:
        return BEHAVIOR_SCHEMA.empty_table()

    timestamps = _get_timestamps(ts, n_samples)

    # Try numeric first
    try:
        data = np.asarray(raw_data, dtype=np.float64)
        return _build_numeric_table(session_id, group_name, series_name, timestamps, data)
    except (ValueError, TypeError):
        pass

    # Fall back to JSON
    return _build_json_table(session_id, group_name, series_name, timestamps, raw_data)


def _build_numeric_table(
    session_id: str,
    group_name: str,
    series_name: str,
    timestamps: np.ndarray,
    data: np.ndarray,
) -> pa.Table:
    """Build table for numeric time series data."""
    n_samples = data.shape[0]

    if data.ndim == 1:
        data = data.reshape(-1, 1)

    values = [row.tolist() for row in data]

    return pa.table(
        {
            "session_id": [session_id] * n_samples,
            "timestamp": timestamps.tolist(),
            "group_name": [group_name] * n_samples,
            "series_name": [series_name] * n_samples,
            "values": values,
            "values_json": [None] * n_samples,
        },
        schema=BEHAVIOR_SCHEMA,
    )


def _build_json_table(
    session_id: str,
    group_name: str,
    series_name: str,
    timestamps: np.ndarray,
    raw_data: object,
) -> pa.Table:
    """Build table for JSON/string time series data."""
    n_samples = len(raw_data)

    json_values = []
    for entry in raw_data:
        if isinstance(entry, str):
            json_values.append(entry)
        else:
            json_values.append(json.dumps(entry))

    return pa.table(
        {
            "session_id": [session_id] * n_samples,
            "timestamp": timestamps.tolist(),
            "group_name": [_clean_group_name(group_name)] * n_samples,
            "series_name": [series_name] * n_samples,
            "values": [None] * n_samples,
            "values_json": json_values,
        },
        schema=BEHAVIOR_SCHEMA,
    )


def _clean_group_name(name: str) -> str:
    """Clean group name from module names like '{"name"- "Frame", "index"- 1}'."""
    if name.startswith("{"):
        try:
            parsed = json.loads(name.replace("-", ":"))
            return parsed.get("name", name)
        except (json.JSONDecodeError, ValueError):
            pass
    return name


def _get_timestamps(ts: object, n_samples: int) -> np.ndarray:
    """Get timestamps from a time series, handling both explicit and rate-based."""
    if ts.timestamps is not None:
        return np.asarray(ts.timestamps[:n_samples], dtype=np.float64)

    rate = getattr(ts, "rate", None)
    starting_time = getattr(ts, "starting_time", 0.0)
    if rate is not None and rate > 0:
        return np.arange(n_samples, dtype=np.float64) / rate + starting_time

    return np.zeros(n_samples, dtype=np.float64)
