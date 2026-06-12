"""Tests for Vicon hand trajectory extraction."""

from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from pynwb import NWBFile
from pynwb.behavior import SpatialSeries

from neurostore.ingestion.extractors.hand_trajectory_extractor import (
    extract_hand_trajectories,
)


def _make_nwb() -> NWBFile:
    return NWBFile(
        session_description="Test session",
        identifier="test_session",
        session_start_time=datetime(2026, 3, 20, 10, 0, 0, tzinfo=ZoneInfo("UTC")),
    )


def test_extract_hand_trajectories_from_vicon_motion() -> None:
    nwb = _make_nwb()
    behavior_module = nwb.create_processing_module(
        name="behavior",
        description="Behavior data",
    )
    behavior_module.add(
        SpatialSeries(
            name="ViconMotion",
            data=np.array(
                [
                    [1.0, 2.0, 3.0],
                    [4.0, 5.0, 6.0],
                ],
                dtype=np.float64,
            ),
            timestamps=np.array([0.25, 0.50], dtype=np.float64),
            reference_frame="world",
        )
    )

    table = extract_hand_trajectories(nwb, "session_1")

    assert table.num_rows == 2
    assert table.schema.names == ["session_id", "timestamp", "x", "y", "z"]
    assert table.column("session_id").to_pylist() == ["session_1", "session_1"]
    assert table.column("timestamp").to_pylist() == pytest.approx([0.25, 0.50])
    assert table.column("x").to_pylist() == pytest.approx([1.0, 4.0])
    assert table.column("y").to_pylist() == pytest.approx([2.0, 5.0])
    assert table.column("z").to_pylist() == pytest.approx([3.0, 6.0])


def test_extract_hand_trajectories_missing_vicon_motion_returns_empty_table() -> None:
    table = extract_hand_trajectories(_make_nwb(), "session_1")

    assert table.num_rows == 0
    assert table.schema.names == ["session_id", "timestamp", "x", "y", "z"]
