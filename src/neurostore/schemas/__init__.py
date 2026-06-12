"""Table schema definitions for neurostore."""

from neurostore.schemas.channels import CHANNELS_SCHEMA
from neurostore.schemas.events import EVENTS_SCHEMA
from neurostore.schemas.hand_trajectories import HAND_TRAJECTORIES_SCHEMA
from neurostore.schemas.markers import MARKERS_SCHEMA
from neurostore.schemas.paradigm_schemas import PARADIGM_SCHEMAS_SCHEMA
from neurostore.schemas.probes import PROBES_SCHEMA
from neurostore.schemas.registry import INGESTION_ORDER, TABLE_REGISTRY, get_table_config
from neurostore.schemas.sessions import SESSIONS_SCHEMA
from neurostore.schemas.spikes import SPIKES_SCHEMA
from neurostore.schemas.trials import TRIALS_SCHEMA
from neurostore.schemas.units import UNITS_SCHEMA

__all__ = [
    "CHANNELS_SCHEMA",
    "EVENTS_SCHEMA",
    "HAND_TRAJECTORIES_SCHEMA",
    "INGESTION_ORDER",
    "MARKERS_SCHEMA",
    "PARADIGM_SCHEMAS_SCHEMA",
    "PROBES_SCHEMA",
    "SESSIONS_SCHEMA",
    "SPIKES_SCHEMA",
    "TABLE_REGISTRY",
    "TRIALS_SCHEMA",
    "UNITS_SCHEMA",
    "get_table_config",
]
