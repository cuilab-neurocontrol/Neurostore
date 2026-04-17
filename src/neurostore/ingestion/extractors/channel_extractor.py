"""Extract channel/electrode information from NWB file."""

import json

import pyarrow as pa
from pynwb import NWBFile

from neurostore.schemas.channels import CHANNELS_SCHEMA


def extract_channels(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract electrode/channel information from NWB electrodes table.

    Maps NWB electrodes to channels with probeinterface-compatible fields.
    Returns an Arrow table matching CHANNELS_SCHEMA.
    """
    electrodes = nwb.electrodes
    if electrodes is None or len(electrodes) == 0:
        return CHANNELS_SCHEMA.empty_table()

    n_electrodes = len(electrodes)

    channel_ids = list(range(n_electrodes))
    session_ids = [session_id] * n_electrodes
    probe_ids = _get_column_safe(electrodes, "group_name", n_electrodes, "unknown")
    shank_ids = _get_column_safe(electrodes, "shank_id", n_electrodes, "0")
    contact_ids = [str(i) for i in range(n_electrodes)]

    x_coords = _get_float_column(electrodes, "x", n_electrodes)
    y_coords = _get_float_column(electrodes, "y", n_electrodes)
    z_coords = _get_float_column(electrodes, "z", n_electrodes)

    brain_regions = _get_column_safe(electrodes, "location", n_electrodes, "")

    metadata_list = [json.dumps({}) for _ in range(n_electrodes)]

    return pa.table(
        {
            "channel_id": channel_ids,
            "session_id": session_ids,
            "probe_id": probe_ids,
            "shank_id": shank_ids,
            "contact_id": contact_ids,
            "x": x_coords,
            "y": y_coords,
            "z": z_coords,
            "brain_region": brain_regions,
            "metadata": metadata_list,
        },
        schema=CHANNELS_SCHEMA,
    )


def _get_column_safe(
    electrodes: object, col_name: str, n: int, default: str
) -> list[str]:
    """Safely extract a string column from electrodes table."""
    try:
        data = electrodes[col_name].data[:]
        return [str(v) for v in data]
    except (KeyError, TypeError):
        return [default] * n


def _get_float_column(electrodes: object, col_name: str, n: int) -> list[float | None]:
    """Safely extract a float column from electrodes table."""
    try:
        data = electrodes[col_name].data[:]
        return [float(v) if v is not None else None for v in data]
    except (KeyError, TypeError):
        return [None] * n
