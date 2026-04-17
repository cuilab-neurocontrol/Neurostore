"""Extract spike timestamps from NWB file."""

import numpy as np
import pyarrow as pa
from pynwb import NWBFile

from neurostore.schemas.spikes import SPIKES_SCHEMA


def extract_spikes(
    nwb: NWBFile,
    session_id: str,
    unit_indices: list[int] | None = None,
) -> pa.Table:
    """Extract spike timestamps from NWB units table.

    Each spike becomes one row: (session_id, unit_id, timestamp).

    Args:
        nwb: NWB file object.
        session_id: Session identifier.
        unit_indices: If provided, only extract spikes for these NWB unit indices.
            The output unit_id will be renumbered 0..N-1 in the order given.

    Returns:
        Arrow table matching SPIKES_SCHEMA.
    """
    units = nwb.units
    if units is None or len(units) == 0:
        return SPIKES_SCHEMA.empty_table()

    if unit_indices is None:
        unit_indices = list(range(len(units)))

    all_session_ids: list[np.ndarray] = []
    all_unit_ids: list[np.ndarray] = []
    all_timestamps: list[np.ndarray] = []

    for new_id, nwb_idx in enumerate(unit_indices):
        spike_times = np.asarray(units["spike_times"][nwb_idx], dtype=np.float64)
        n_spikes = len(spike_times)

        if n_spikes == 0:
            continue

        all_session_ids.append(np.full(n_spikes, session_id, dtype=object))
        all_unit_ids.append(np.full(n_spikes, new_id, dtype=np.int64))
        all_timestamps.append(spike_times)

    if not all_timestamps:
        return SPIKES_SCHEMA.empty_table()

    return pa.table(
        {
            "session_id": pa.array(np.concatenate(all_session_ids), type=pa.string()),
            "unit_id": pa.array(np.concatenate(all_unit_ids), type=pa.int64()),
            "timestamp": pa.array(np.concatenate(all_timestamps), type=pa.float64()),
        },
        schema=SPIKES_SCHEMA,
    )
