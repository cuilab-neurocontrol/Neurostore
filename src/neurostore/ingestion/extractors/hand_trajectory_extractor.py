"""Extract hand trajectories from NWB Vicon motion data."""

import numpy as np
import pyarrow as pa
from pynwb import NWBFile

from neurostore.schemas.hand_trajectories import HAND_TRAJECTORIES_SCHEMA


def extract_hand_trajectories(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract Vicon hand trajectories into the hand_trajectories table.

    Missing Vicon motion data is normal for some sessions and returns an empty
    table. The first three ViconMotion data columns are interpreted as x, y, z.
    """
    vicon_motion = _find_vicon_motion(nwb)
    if vicon_motion is None:
        return HAND_TRAJECTORIES_SCHEMA.empty_table()

    try:
        data = np.asarray(vicon_motion.data[:], dtype=np.float64)
    except (AttributeError, TypeError, ValueError):
        return HAND_TRAJECTORIES_SCHEMA.empty_table()

    if data.ndim != 2 or data.shape[0] == 0 or data.shape[1] < 3:
        return HAND_TRAJECTORIES_SCHEMA.empty_table()

    timestamps = _get_timestamps(vicon_motion, data.shape[0])
    if timestamps.shape[0] != data.shape[0]:
        n_samples = min(timestamps.shape[0], data.shape[0])
        if n_samples == 0:
            return HAND_TRAJECTORIES_SCHEMA.empty_table()
        data = data[:n_samples]
        timestamps = timestamps[:n_samples]

    return pa.table(
        {
            "session_id": [session_id] * data.shape[0],
            "timestamp": timestamps.tolist(),
            "x": data[:, 0].tolist(),
            "y": data[:, 1].tolist(),
            "z": data[:, 2].tolist(),
        },
        schema=HAND_TRAJECTORIES_SCHEMA,
    )


def _find_vicon_motion(nwb: NWBFile) -> object | None:
    """Find the ViconMotion SpatialSeries in the standard behavior module."""
    behavior_module = nwb.processing.get("behavior")
    if behavior_module is None:
        return None
    return behavior_module.data_interfaces.get("ViconMotion")


def _get_timestamps(ts: object, n_samples: int) -> np.ndarray:
    """Get timestamps from an NWB time series, handling explicit and rate-based data."""
    timestamps = getattr(ts, "timestamps", None)
    if timestamps is not None:
        return np.asarray(timestamps[:n_samples], dtype=np.float64)

    rate = getattr(ts, "rate", None)
    starting_time = getattr(ts, "starting_time", 0.0)
    if rate is not None and rate > 0:
        return np.arange(n_samples, dtype=np.float64) / rate + starting_time

    return np.zeros(n_samples, dtype=np.float64)
