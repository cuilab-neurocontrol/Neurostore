"""Extract unit information from NWB file."""

import json

import numpy as np
import pyarrow as pa
from pynwb import NWBFile

from neurostore.schemas.units import UNITS_SCHEMA


def extract_units(
    nwb: NWBFile,
    session_id: str,
    sorter_filter: str | None = None,
) -> tuple[pa.Table, list[int]]:
    """Extract sorted unit information from NWB units table.

    Args:
        nwb: NWB file object.
        session_id: Session identifier.
        sorter_filter: If set, only include units with this sorter label.

    Returns:
        Tuple of (Arrow table matching UNITS_SCHEMA, list of original NWB indices
        for the selected units — used by spike_extractor to match).
    """
    units = nwb.units
    if units is None or len(units) == 0:
        return UNITS_SCHEMA.empty_table(), []

    n_units = len(units)
    selected_indices = _get_selected_indices(units, n_units, sorter_filter)

    if not selected_indices:
        return UNITS_SCHEMA.empty_table(), []

    n_selected = len(selected_indices)

    unit_ids = list(range(n_selected))
    session_ids = [session_id] * n_selected

    channel_ids = _get_channel_ids(units, selected_indices)
    brain_regions = _get_brain_regions(nwb, units, selected_indices)
    metadata_list = _get_metadata(units, selected_indices)

    table = pa.table(
        {
            "unit_id": unit_ids,
            "session_id": session_ids,
            "channel_id": channel_ids,
            "brain_region": brain_regions,
            "metadata": metadata_list,
        },
        schema=UNITS_SCHEMA,
    )
    return table, selected_indices


def _get_selected_indices(
    units: object, n_units: int, sorter_filter: str | None
) -> list[int]:
    """Get indices of units matching the sorter filter."""
    if sorter_filter is None:
        return list(range(n_units))

    try:
        sorters = units["sorter"].data[:]
        return [i for i in range(n_units) if str(sorters[i]) == sorter_filter]
    except (KeyError, TypeError):
        # No sorter column — cannot verify sorter, reject all units
        return []


def _get_channel_ids(units: object, indices: list[int]) -> list[int]:
    """Extract channel ID for each selected unit using chn_id column."""
    try:
        chn_ids = units["chn_id"].data[:]
        return [int(chn_ids[i]) for i in indices]
    except (KeyError, TypeError):
        # Fallback to electrodes
        try:
            electrodes = units["electrodes"]
            channels = []
            for i in indices:
                electrode_indices = electrodes[i]
                if hasattr(electrode_indices, "__len__") and len(electrode_indices) > 0:
                    channels.append(int(electrode_indices[0]))
                elif hasattr(electrode_indices, "item"):
                    channels.append(int(electrode_indices.item()))
                else:
                    channels.append(0)
            return channels
        except (KeyError, TypeError, IndexError):
            return [0] * len(indices)


def _get_brain_regions(
    nwb: NWBFile, units: object, indices: list[int]
) -> list[str]:
    """Get brain region for each selected unit."""
    # Try electrode_group first (more reliable for multi-shank probes)
    try:
        regions = []
        for i in indices:
            eg = units["electrode_group"][i]
            regions.append(getattr(eg, "location", "") or "")
        return regions
    except (KeyError, TypeError, IndexError):
        pass

    # Fallback to electrodes table
    electrodes = nwb.electrodes
    if electrodes is None:
        return [""] * len(indices)

    try:
        locations = electrodes["location"].data[:]
        chn_ids = _get_channel_ids(units, indices)
        return [
            str(locations[ch_id]) if ch_id < len(locations) else ""
            for ch_id in chn_ids
        ]
    except (KeyError, TypeError):
        return [""] * len(indices)


def _get_metadata(units: object, indices: list[int]) -> list[str]:
    """Extract sorting metadata for each selected unit."""
    metadata_list = []
    for i in indices:
        meta = {}
        try:
            sorting_info = str(units["sorting_info"].data[i])
            if sorting_info and sorting_info != "NA":
                meta["sorting_info"] = json.loads(sorting_info)
        except (KeyError, TypeError, json.JSONDecodeError):
            pass

        try:
            meta["sorter"] = str(units["sorter"].data[i])
        except (KeyError, TypeError):
            pass

        metadata_list.append(json.dumps(meta))
    return metadata_list
