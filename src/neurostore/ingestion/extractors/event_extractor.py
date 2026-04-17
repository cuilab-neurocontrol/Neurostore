"""Extract events from NWB file (optional table)."""

import pyarrow as pa
from pynwb import NWBFile

from neurostore.schemas.events import EVENTS_SCHEMA


def extract_events(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract events from NWB file.

    Events are optional — returns empty table if no event data found.
    Future implementations can extract from NWB processing modules
    or custom extensions.

    Returns an Arrow table matching EVENTS_SCHEMA.
    """
    # Events are optional and their source in NWB varies by lab
    # Return empty table for now; extend as needed
    return EVENTS_SCHEMA.empty_table()
