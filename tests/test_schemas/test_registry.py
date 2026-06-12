"""Tests for schema registry."""

import pytest
import pyarrow as pa

from neurostore.schemas.registry import (
    INGESTION_ORDER,
    TABLE_REGISTRY,
    get_table_config,
)


class TestTableRegistry:
    def test_all_eleven_tables_registered(self) -> None:
        assert len(TABLE_REGISTRY) == 11

    def test_expected_tables_exist(self) -> None:
        expected = {
            "sessions", "probes", "channels", "units", "spikes",
            "trials", "markers", "behavior", "hand_trajectories",
            "events", "paradigm_schemas",
        }
        assert set(TABLE_REGISTRY.keys()) == expected

    def test_get_table_config_valid(self) -> None:
        config = get_table_config("spikes")
        assert config.name == "spikes"
        assert len(config.schema) == 3
        assert config.partition_columns == ("session_id",)

    def test_get_table_config_invalid(self) -> None:
        with pytest.raises(KeyError, match="not found"):
            get_table_config("nonexistent")

    def test_ingestion_order_sessions_last(self) -> None:
        assert INGESTION_ORDER[-1] == "sessions"

    def test_ingestion_order_covers_all_tables(self) -> None:
        assert set(INGESTION_ORDER) == set(TABLE_REGISTRY.keys())

    def test_registry_is_immutable(self) -> None:
        with pytest.raises(TypeError):
            TABLE_REGISTRY["new_table"] = None  # type: ignore

    def test_spikes_partitioned_by_session(self) -> None:
        config = get_table_config("spikes")
        assert "session_id" in config.partition_columns

    def test_hand_trajectories_config(self) -> None:
        config = get_table_config("hand_trajectories")
        assert config.schema.names == ["session_id", "timestamp", "x", "y", "z"]
        assert config.schema.field("session_id").type == pa.string()
        assert config.schema.field("timestamp").type == pa.float64()
        assert config.schema.field("x").type == pa.float64()
        assert config.schema.field("y").type == pa.float64()
        assert config.schema.field("z").type == pa.float64()
        assert config.partition_columns == ("session_id",)
        assert config.sort_columns == ("timestamp",)

    def test_sessions_not_partitioned(self) -> None:
        config = get_table_config("sessions")
        assert config.partition_columns == ()
