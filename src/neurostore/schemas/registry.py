"""Central schema registry for all neurostore tables."""

from dataclasses import dataclass
from types import MappingProxyType

import pyarrow as pa

from neurostore.schemas.behavior import (
    BEHAVIOR_SCHEMA,
    PARTITION_COLUMNS as BEHAVIOR_PARTITIONS,
    SORT_COLUMNS as BEHAVIOR_SORT,
)
from neurostore.schemas.channels import (
    CHANNELS_SCHEMA,
    PARTITION_COLUMNS as CHANNELS_PARTITIONS,
    SORT_COLUMNS as CHANNELS_SORT,
)
from neurostore.schemas.events import (
    EVENTS_SCHEMA,
    PARTITION_COLUMNS as EVENTS_PARTITIONS,
    SORT_COLUMNS as EVENTS_SORT,
)
from neurostore.schemas.hand_trajectories import (
    HAND_TRAJECTORIES_SCHEMA,
    PARTITION_COLUMNS as HAND_TRAJECTORIES_PARTITIONS,
    SORT_COLUMNS as HAND_TRAJECTORIES_SORT,
)
from neurostore.schemas.markers import (
    MARKERS_SCHEMA,
    PARTITION_COLUMNS as MARKERS_PARTITIONS,
    SORT_COLUMNS as MARKERS_SORT,
)
from neurostore.schemas.paradigm_schemas import (
    PARADIGM_SCHEMAS_SCHEMA,
    PARTITION_COLUMNS as PARADIGM_PARTITIONS,
    SORT_COLUMNS as PARADIGM_SORT,
)
from neurostore.schemas.probes import (
    PROBES_SCHEMA,
    PARTITION_COLUMNS as PROBES_PARTITIONS,
    SORT_COLUMNS as PROBES_SORT,
)
from neurostore.schemas.sessions import (
    SESSIONS_SCHEMA,
    PARTITION_COLUMNS as SESSIONS_PARTITIONS,
    SORT_COLUMNS as SESSIONS_SORT,
)
from neurostore.schemas.spikes import (
    SPIKES_SCHEMA,
    PARTITION_COLUMNS as SPIKES_PARTITIONS,
    SORT_COLUMNS as SPIKES_SORT,
)
from neurostore.schemas.trials import (
    TRIALS_SCHEMA,
    PARTITION_COLUMNS as TRIALS_PARTITIONS,
    SORT_COLUMNS as TRIALS_SORT,
)
from neurostore.schemas.units import (
    UNITS_SCHEMA,
    PARTITION_COLUMNS as UNITS_PARTITIONS,
    SORT_COLUMNS as UNITS_SORT,
)


@dataclass(frozen=True)
class TableConfig:
    """Immutable configuration for a Delta Lake table."""

    name: str
    schema: pa.Schema
    partition_columns: tuple[str, ...]
    sort_columns: tuple[str, ...]


# Write sessions LAST during ingestion as "completion marker"
INGESTION_ORDER: tuple[str, ...] = (
    "probes",
    "channels",
    "units",
    "spikes",
    "trials",
    "markers",
    "behavior",
    "hand_trajectories",
    "events",
    "paradigm_schemas",
    "sessions",
)

_REGISTRY: dict[str, TableConfig] = {
    "behavior": TableConfig("behavior", BEHAVIOR_SCHEMA, BEHAVIOR_PARTITIONS, BEHAVIOR_SORT),
    "hand_trajectories": TableConfig(
        "hand_trajectories",
        HAND_TRAJECTORIES_SCHEMA,
        HAND_TRAJECTORIES_PARTITIONS,
        HAND_TRAJECTORIES_SORT,
    ),
    "sessions": TableConfig("sessions", SESSIONS_SCHEMA, SESSIONS_PARTITIONS, SESSIONS_SORT),
    "probes": TableConfig("probes", PROBES_SCHEMA, PROBES_PARTITIONS, PROBES_SORT),
    "channels": TableConfig("channels", CHANNELS_SCHEMA, CHANNELS_PARTITIONS, CHANNELS_SORT),
    "units": TableConfig("units", UNITS_SCHEMA, UNITS_PARTITIONS, UNITS_SORT),
    "spikes": TableConfig("spikes", SPIKES_SCHEMA, SPIKES_PARTITIONS, SPIKES_SORT),
    "trials": TableConfig("trials", TRIALS_SCHEMA, TRIALS_PARTITIONS, TRIALS_SORT),
    "markers": TableConfig("markers", MARKERS_SCHEMA, MARKERS_PARTITIONS, MARKERS_SORT),
    "events": TableConfig("events", EVENTS_SCHEMA, EVENTS_PARTITIONS, EVENTS_SORT),
    "paradigm_schemas": TableConfig(
        "paradigm_schemas", PARADIGM_SCHEMAS_SCHEMA, PARADIGM_PARTITIONS, PARADIGM_SORT
    ),
}

TABLE_REGISTRY: MappingProxyType[str, TableConfig] = MappingProxyType(_REGISTRY)


def get_table_config(name: str) -> TableConfig:
    """Get table configuration by name.

    Raises:
        KeyError: If table name is not found in registry.
    """
    if name not in TABLE_REGISTRY:
        available = ", ".join(sorted(TABLE_REGISTRY.keys()))
        raise KeyError(f"Table '{name}' not found. Available tables: {available}")
    return TABLE_REGISTRY[name]
