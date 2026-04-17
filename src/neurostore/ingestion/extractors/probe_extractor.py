"""Extract probe information from NWB file."""

import json

import pyarrow as pa
from pynwb import NWBFile

from neurostore.schemas.probes import PROBES_SCHEMA


def extract_probes(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract probe information from NWB electrode groups.

    Each electrode group in NWB maps to one probe.
    Returns an Arrow table matching PROBES_SCHEMA.
    """
    electrode_groups = nwb.electrode_groups
    if not electrode_groups:
        return PROBES_SCHEMA.empty_table()

    rows = [
        _extract_single_probe(group_name, group, session_id)
        for group_name, group in electrode_groups.items()
    ]

    return pa.concat_tables(rows)


def _extract_single_probe(
    group_name: str, group: object, session_id: str
) -> pa.Table:
    """Extract a single probe from an electrode group."""
    device = getattr(group, "device", None)

    manufacturer = ""
    model_name = ""
    if device is not None:
        manufacturer = getattr(device, "manufacturer", "") or ""
        model_name = getattr(device, "name", "") or ""

    description = getattr(group, "description", "") or ""
    location = getattr(group, "location", "") or ""

    metadata = json.dumps({
        "description": description,
        "location": location,
    })

    return pa.table(
        {
            "probe_id": [group_name],
            "session_id": [session_id],
            "manufacturer": [manufacturer],
            "model_name": [model_name],
            "serial_number": [""],
            "ndim": [2],
            "si_units": ["um"],
            "n_shanks": [1],
            "metadata": [metadata],
        },
        schema=PROBES_SCHEMA,
    )
