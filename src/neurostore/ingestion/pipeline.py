"""NWB ingestion pipeline orchestrator."""

import logging
import os
from dataclasses import dataclass

import pyarrow as pa
from pynwb import NWBHDF5IO, NWBFile

from neurostore.ingestion.extractors.behavior_extractor import extract_behavior
from neurostore.ingestion.extractors.channel_extractor import extract_channels
from neurostore.ingestion.extractors.event_extractor import extract_events
from neurostore.ingestion.extractors.hand_trajectory_extractor import extract_hand_trajectories
from neurostore.ingestion.extractors.marker_extractor import extract_markers
from neurostore.ingestion.extractors.probe_extractor import extract_probes
from neurostore.ingestion.extractors.session_extractor import extract_session
from neurostore.ingestion.extractors.spike_extractor import extract_spikes
from neurostore.ingestion.extractors.trial_extractor import extract_trials
from neurostore.ingestion.extractors.unit_extractor import extract_units
from neurostore.ingestion.path_parser import PathMetadata, parse_nwb_path
from neurostore.schemas.registry import INGESTION_ORDER
from neurostore.storage.config import StorageConfig
from neurostore.storage.writer import append_to_table, delete_session, session_exists

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IngestResult:
    """Immutable result of an ingestion operation."""

    session_id: str
    source_nwb: str
    success: bool
    row_counts: dict[str, int]
    error: str | None = None


def ingest_session(
    config: StorageConfig,
    nwb_path: str,
    sorter_filter: str | None = None,
    force: bool = False,
    overrides: PathMetadata | None = None,
) -> IngestResult:
    """Ingest a single NWB file into neurostore Delta Lake tables.

    Writes tables in INGESTION_ORDER, with sessions written LAST
    as the "completion marker".

    Args:
        config: Storage configuration.
        nwb_path: Path to the NWB file.
        sorter_filter: If set, only ingest units with this sorter label.
        force: If True, delete existing data for this session and re-ingest.
        overrides: Optional PathMetadata whose non-empty fields override values
            parsed from the file path. Useful when the path structure doesn't
            carry all needed metadata (e.g. Blackrock files).

    Returns:
        IngestResult with row counts per table.
    """
    nwb_path = os.path.abspath(nwb_path)
    path_meta = parse_nwb_path(nwb_path, overrides)
    session_id = path_meta.session_id

    if session_exists(config, nwb_path):
        if not force:
            logger.info("Session already ingested: %s", nwb_path)
            return IngestResult(
                session_id=session_id,
                source_nwb=nwb_path,
                success=True,
                row_counts={},
                error="already_ingested",
            )
        logger.info("Force re-ingesting, deleting old data for session: %s", session_id)
        delete_session(config, session_id)

    try:
        with NWBHDF5IO(nwb_path, "r") as io:
            nwb = io.read()
            return _extract_and_write(config, nwb, session_id, nwb_path, sorter_filter, path_meta)
    except Exception as e:
        logger.error("Failed to ingest %s: %s", nwb_path, e)
        return IngestResult(
            session_id=session_id,
            source_nwb=nwb_path,
            success=False,
            row_counts={},
            error=str(e),
        )


def _extract_and_write(
    config: StorageConfig,
    nwb: NWBFile,
    session_id: str,
    nwb_path: str,
    sorter_filter: str | None,
    path_meta: object = None,
) -> IngestResult:
    """Extract all data from NWB and write to Delta Lake tables.

    Order follows INGESTION_ORDER, with sessions written last as a completion marker.
    """
    # Extract units first to get selected indices for spike extraction
    units_table, selected_indices = extract_units(nwb, session_id, sorter_filter)

    # Skip session if sorter_filter was set but no matching units found
    if sorter_filter is not None and units_table.num_rows == 0:
        logger.info(
            "No units matching sorter '%s' in %s — skipping session",
            sorter_filter, nwb_path,
        )
        return IngestResult(
            session_id=session_id,
            source_nwb=nwb_path,
            success=True,
            row_counts={},
            error="no_matching_units",
        )

    extracted: dict[str, pa.Table] = {
        "probes": extract_probes(nwb, session_id),
        "channels": extract_channels(nwb, session_id),
        "units": units_table,
        "spikes": extract_spikes(nwb, session_id, selected_indices or None),
        "trials": extract_trials(nwb, session_id),
        "markers": extract_markers(nwb, session_id),
        "behavior": extract_behavior(nwb, session_id),
        "hand_trajectories": extract_hand_trajectories(nwb, session_id),
        "events": extract_events(nwb, session_id),
        "sessions": extract_session(nwb, session_id, nwb_path, path_meta),
    }

    row_counts: dict[str, int] = {}

    for table_name in INGESTION_ORDER:
        if table_name not in extracted:
            continue
        table_data = extracted[table_name]
        row_counts[table_name] = table_data.num_rows

        if table_data.num_rows > 0:
            append_to_table(config, table_name, table_data)
            logger.info(
                "Wrote %d rows to %s for session %s",
                table_data.num_rows, table_name, session_id,
            )

    return IngestResult(
        session_id=session_id,
        source_nwb=nwb_path,
        success=True,
        row_counts=row_counts,
    )

