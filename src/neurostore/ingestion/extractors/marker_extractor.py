"""Extract event markers from NWB file."""

import json
import uuid

import numpy as np
import pyarrow as pa
from pynwb import NWBFile

from neurostore.schemas.markers import MARKERS_SCHEMA


def extract_markers(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract event markers from NWB processing modules, epochs, and trials.

    Markers are extracted from (in order):
    1. Processing modules — BehavioralEvents time series (e.g. PsychoPy markers)
    2. NWB epochs (time intervals)
    3. Trial start/stop times (if trials exist)

    Returns an Arrow table matching MARKERS_SCHEMA.
    """
    all_tables = []

    processing_markers = _extract_from_processing(nwb, session_id)
    if processing_markers.num_rows > 0:
        all_tables.append(processing_markers)

    epoch_markers = _extract_from_epochs(nwb, session_id)
    if epoch_markers.num_rows > 0:
        all_tables.append(epoch_markers)

    trial_markers = _extract_from_trials(nwb, session_id)
    if trial_markers.num_rows > 0:
        all_tables.append(trial_markers)

    if not all_tables:
        return MARKERS_SCHEMA.empty_table()

    return pa.concat_tables(all_tables)


def _extract_from_processing(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract markers from NWB processing modules.

    Looks for BehavioralEvents containers in all processing modules.
    """
    from pynwb.behavior import BehavioralEvents

    marker_ids = []
    session_ids = []
    timestamps_list = []
    marker_types = []
    metadata_list = []

    for mod_name, mod in nwb.processing.items():
        for container_name, container in mod.data_interfaces.items():
            if not isinstance(container, BehavioralEvents):
                continue

            for ts_name, ts in container.time_series.items():
                data = ts.data[:]
                ts_values = np.asarray(ts.timestamps[:], dtype=np.float64)

                for i in range(len(data)):
                    marker_type, meta = _parse_marker_value(data[i])

                    marker_ids.append(str(uuid.uuid4()))
                    session_ids.append(session_id)
                    timestamps_list.append(float(ts_values[i]))
                    marker_types.append(marker_type)
                    meta["source_module"] = mod_name
                    meta["source_container"] = container_name
                    meta["source_timeseries"] = ts_name
                    metadata_list.append(json.dumps(meta))

    if not marker_ids:
        return MARKERS_SCHEMA.empty_table()

    return pa.table(
        {
            "marker_id": marker_ids,
            "session_id": session_ids,
            "timestamp": timestamps_list,
            "marker_type": marker_types,
            "metadata": metadata_list,
        },
        schema=MARKERS_SCHEMA,
    )


def _parse_marker_value(value: object) -> tuple[str, dict]:
    """Parse a marker value into (marker_type, metadata dict).

    Handles:
    - JSON strings like '{"Event": "Center on", "Marker": 1}'
    - Plain strings like '"Trial complete,right touch"'
    - Integer marker codes
    """
    if isinstance(value, (int, np.integer)):
        return f"marker_{int(value)}", {"marker_code": int(value)}

    value_str = str(value).strip('"')

    try:
        parsed = json.loads(value_str) if value_str.startswith("{") else None
    except (json.JSONDecodeError, ValueError):
        parsed = None

    if parsed and isinstance(parsed, dict):
        event = parsed.get("Event", "unknown")
        marker_code = parsed.get("Marker", None)
        return event, {"marker_code": marker_code}

    # Plain string marker (e.g. "Trial complete,right touch")
    return value_str, {}


def _extract_from_epochs(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract markers from NWB epochs."""
    epochs = nwb.epochs
    if epochs is None or len(epochs) == 0:
        return MARKERS_SCHEMA.empty_table()

    n_epochs = len(epochs)
    marker_ids = []
    session_ids = []
    timestamps = []
    marker_types = []
    metadata_list = []

    for i in range(n_epochs):
        start = float(epochs["start_time"].data[i])
        stop = float(epochs["stop_time"].data[i])

        tags = ""
        try:
            tags = str(epochs["tags"].data[i])
        except (KeyError, TypeError):
            pass

        marker_ids.extend([str(uuid.uuid4()), str(uuid.uuid4())])
        session_ids.extend([session_id, session_id])
        timestamps.extend([start, stop])
        marker_types.extend(["epoch_start", "epoch_stop"])
        metadata_list.extend([
            json.dumps({"tags": tags, "epoch_index": i}),
            json.dumps({"tags": tags, "epoch_index": i}),
        ])

    return pa.table(
        {
            "marker_id": marker_ids,
            "session_id": session_ids,
            "timestamp": timestamps,
            "marker_type": marker_types,
            "metadata": metadata_list,
        },
        schema=MARKERS_SCHEMA,
    )


def _extract_from_trials(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract markers from trial boundaries."""
    trials = nwb.trials
    if trials is None or len(trials) == 0:
        return MARKERS_SCHEMA.empty_table()

    n_trials = len(trials)
    marker_ids = []
    session_ids = []
    timestamps = []
    marker_types = []
    metadata_list = []

    for i in range(n_trials):
        start = float(trials["start_time"].data[i])
        stop = float(trials["stop_time"].data[i])

        marker_ids.extend([str(uuid.uuid4()), str(uuid.uuid4())])
        session_ids.extend([session_id, session_id])
        timestamps.extend([start, stop])
        marker_types.extend(["trial_start", "trial_stop"])
        metadata_list.extend([
            json.dumps({"trial_index": i}),
            json.dumps({"trial_index": i}),
        ])

    return pa.table(
        {
            "marker_id": marker_ids,
            "session_id": session_ids,
            "timestamp": timestamps,
            "marker_type": marker_types,
            "metadata": metadata_list,
        },
        schema=MARKERS_SCHEMA,
    )
