"""End-to-end tests for NWB ingestion pipeline."""

import pytest

from neurostore.ingestion.pipeline import ingest_session
from neurostore.storage.catalog import Catalog
from neurostore.storage.config import StorageConfig
from neurostore.storage.reader import read_table, read_table_as_polars
from neurostore.validation.integrity import validate_round_trip


class TestIngestSession:
    """Test the full ingestion pipeline."""

    def test_ingest_creates_all_tables(
        self, tmp_storage: StorageConfig, sample_nwb_path: str
    ) -> None:
        result = ingest_session(tmp_storage, sample_nwb_path)

        assert result.success is True
        assert result.error is None
        assert result.row_counts["sessions"] == 1
        assert result.row_counts["probes"] == 1
        assert result.row_counts["channels"] == 32
        assert result.row_counts["units"] == 10
        assert result.row_counts["spikes"] > 0
        assert result.row_counts["trials"] == 20
        assert result.row_counts["markers"] > 0
        assert result.row_counts["hand_trajectories"] == 3

        hand_trajectories = read_table_as_polars(
            tmp_storage,
            "hand_trajectories",
            filters=[("session_id", "=", result.session_id)],
        )
        assert hand_trajectories.shape[0] == 3
        first_row = hand_trajectories.sort("timestamp").row(0, named=True)
        assert first_row["timestamp"] == pytest.approx(0.1)
        assert first_row["x"] == pytest.approx(1.0)
        assert first_row["y"] == pytest.approx(2.0)
        assert first_row["z"] == pytest.approx(3.0)

    def test_catalog_hand_trajectories(
        self, tmp_storage: StorageConfig, sample_nwb_path: str
    ) -> None:
        result = ingest_session(tmp_storage, sample_nwb_path)
        catalog = Catalog(tmp_storage)

        hand_trajectories = catalog.hand_trajectories(result.session_id)

        assert hand_trajectories.shape[0] == 3
        first_row = hand_trajectories.sort("timestamp").row(0, named=True)
        assert first_row["timestamp"] == pytest.approx(0.1)
        assert first_row["x"] == pytest.approx(1.0)
        assert first_row["y"] == pytest.approx(2.0)
        assert first_row["z"] == pytest.approx(3.0)

    def test_catalog_hand_trajectories_missing_table_returns_empty(
        self, tmp_storage: StorageConfig
    ) -> None:
        catalog = Catalog(tmp_storage)

        hand_trajectories = catalog.hand_trajectories("missing_session")

        assert hand_trajectories.shape == (0, 5)
        assert hand_trajectories.columns == ["session_id", "timestamp", "x", "y", "z"]

    def test_ingest_is_idempotent(
        self, tmp_storage: StorageConfig, sample_nwb_path: str
    ) -> None:
        result1 = ingest_session(tmp_storage, sample_nwb_path)
        assert result1.success is True

        result2 = ingest_session(tmp_storage, sample_nwb_path)
        assert result2.success is True
        assert result2.error == "already_ingested"

        # Should still have exactly 1 session
        sessions = read_table(tmp_storage, "sessions")
        assert sessions.num_rows == 1

    def test_session_metadata(
        self, tmp_storage: StorageConfig, sample_nwb_path: str
    ) -> None:
        ingest_session(tmp_storage, sample_nwb_path)
        sessions = read_table_as_polars(tmp_storage, "sessions")

        row = sessions.row(0, named=True)
        assert row["subject"] == "monkey_A"
        assert row["paradigm"] == "delayed_reach"
        assert row["n_channels"] == 32
        assert row["has_trials"] is True

    def test_spike_data_integrity(
        self, tmp_storage: StorageConfig, sample_nwb_path: str
    ) -> None:
        result = ingest_session(tmp_storage, sample_nwb_path)
        session_id = result.session_id

        spikes = read_table_as_polars(
            tmp_storage, "spikes", filters=[("session_id", "=", session_id)]
        )

        # Should have 10 unique unit IDs
        unique_units = spikes["unit_id"].unique()
        assert len(unique_units) == 10

        # All timestamps should be positive
        assert (spikes["timestamp"] >= 0).all()

    def test_trial_params_as_json(
        self, tmp_storage: StorageConfig, sample_nwb_path: str
    ) -> None:
        import json

        result = ingest_session(tmp_storage, sample_nwb_path)
        session_id = result.session_id

        trials = read_table_as_polars(
            tmp_storage, "trials", filters=[("session_id", "=", session_id)]
        )
        assert trials.shape[0] == 20

        # Each trial should have JSON params with outcome and target_direction
        first_params = json.loads(trials["params"][0])
        assert "outcome" in first_params
        assert "target_direction" in first_params

    def test_round_trip_validation(
        self, tmp_storage: StorageConfig, sample_nwb_path: str
    ) -> None:
        result = ingest_session(tmp_storage, sample_nwb_path)
        report = validate_round_trip(tmp_storage, sample_nwb_path, result.session_id)

        assert report.all_passed, (
            f"Validation failed: "
            + "; ".join(c.detail for c in report.checks if not c.passed)
        )
