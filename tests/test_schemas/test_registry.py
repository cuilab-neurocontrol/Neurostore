"""Tests for schema registry."""

import pytest

from neurostore.schemas.registry import (
    INGESTION_ORDER,
    TABLE_REGISTRY,
    get_table_config,
)


class TestTableRegistry:
    def test_all_nine_tables_registered(self) -> None:
        assert len(TABLE_REGISTRY) == 9

    def test_expected_tables_exist(self) -> None:
        expected = {
            "sessions", "probes", "channels", "units", "spikes",
            "trials", "markers", "events", "paradigm_schemas",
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

    def test_sessions_not_partitioned(self) -> None:
        config = get_table_config("sessions")
        assert config.partition_columns == ()
