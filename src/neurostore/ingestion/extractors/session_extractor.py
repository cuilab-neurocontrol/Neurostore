"""Extract session metadata from NWB file."""

import json

import numpy as np
import pyarrow as pa
from pynwb import NWBFile

from neurostore.ingestion.path_parser import PathMetadata
from neurostore.schemas.sessions import SESSIONS_SCHEMA


def extract_session(
    nwb: NWBFile,
    session_id: str,
    source_nwb: str,
    path_meta: PathMetadata | None = None,
) -> pa.Table:
    """Extract session metadata from an NWB file.

    Combines NWB intrinsic metadata with path-derived metadata.
    Returns a single-row Arrow table matching SESSIONS_SCHEMA.
    """
    electrodes = nwb.electrodes
    n_channels = len(electrodes) if electrodes is not None else 0

    has_trials = nwb.trials is not None and len(nwb.trials) > 0

    paradigm = _extract_paradigm(nwb, path_meta)

    metadata = json.dumps(_build_metadata(nwb, path_meta))

    return pa.table(
        {
            "session_id": [session_id],
            "subject": [_extract_subject(nwb, path_meta)],
            "date": [nwb.session_start_time],
            "paradigm": [paradigm],
            "n_channels": [n_channels],
            "duration": [_estimate_duration(nwb)],
            "source_nwb": [source_nwb],
            "has_trials": [has_trials],
            "metadata": [metadata],
        },
        schema=SESSIONS_SCHEMA,
    )


def _extract_subject(nwb: NWBFile, path_meta: PathMetadata | None = None) -> str:
    """Extract subject ID, preferring path-derived over NWB metadata."""
    if path_meta and path_meta.subject != "unknown":
        return path_meta.subject
    if nwb.subject is not None:
        return nwb.subject.subject_id or "unknown"
    return "unknown"


def _extract_paradigm(nwb: NWBFile, path_meta: PathMetadata | None) -> str:
    """Extract paradigm name, preferring path-derived over NWB metadata."""
    if path_meta and path_meta.paradigm != "unknown":
        return path_meta.paradigm

    if nwb.protocol:
        return nwb.protocol
    return "unknown"


def _extract_devices(nwb: NWBFile) -> list[dict]:
    """Extract device/electrode information from NWB."""
    devices = []
    for name, dev in nwb.devices.items():
        devices.append({
            "name": name,
            "manufacturer": getattr(dev, "manufacturer", "") or "",
            "description": getattr(dev, "description", "") or "",
        })
    return devices


def _extract_brain_regions(nwb: NWBFile) -> list[str]:
    """Extract all recorded brain regions."""
    regions = []
    for _, eg in nwb.electrode_groups.items():
        loc = getattr(eg, "location", "")
        if loc and loc not in regions:
            regions.append(loc)
    return regions


def _build_metadata(nwb: NWBFile, path_meta: PathMetadata | None) -> dict:
    """Build comprehensive metadata dict."""
    meta: dict = {}

    # Path-derived
    if path_meta:
        meta["dataset"] = path_meta.dataset
        meta["category"] = path_meta.category
        meta["session_number"] = path_meta.session_number
        meta["control_mode"] = path_meta.control_mode

    # Subject details
    if nwb.subject:
        meta["species"] = nwb.subject.species or ""
        meta["age"] = nwb.subject.age or ""
        meta["sex"] = nwb.subject.sex or ""

    # Devices / electrodes
    meta["devices"] = _extract_devices(nwb)
    meta["brain_regions"] = _extract_brain_regions(nwb)

    # NWB descriptive fields
    if nwb.experiment_description:
        meta["experiment_description"] = nwb.experiment_description
    if nwb.session_description:
        meta["session_description"] = nwb.session_description
    if nwb.institution:
        meta["institution"] = nwb.institution
    if nwb.lab:
        meta["lab"] = nwb.lab

    return meta


def _estimate_duration(nwb: NWBFile) -> float:
    """Estimate session duration as max_time - min_time."""
    min_time = float("inf")
    max_time = 0.0

    if nwb.units is not None and len(nwb.units) > 0:
        for unit_idx in range(len(nwb.units)):
            spike_times = nwb.units["spike_times"][unit_idx]
            if len(spike_times) > 0:
                times = np.asarray(spike_times, dtype=np.float64)
                min_time = min(min_time, float(times[0]))
                max_time = max(max_time, float(times[-1]))

    if nwb.trials is not None and len(nwb.trials) > 0:
        start_times = nwb.trials["start_time"].data[:]
        stop_times = nwb.trials["stop_time"].data[:]
        min_time = min(min_time, float(min(start_times)))
        max_time = max(max_time, float(max(stop_times)))

    if max_time > min_time:
        return max_time - min_time

    return 0.0
