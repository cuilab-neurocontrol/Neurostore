"""Shared test fixtures for neurostore tests."""

import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from pynwb import NWBHDF5IO, NWBFile
from pynwb.behavior import SpatialSeries
from pynwb.ecephys import ElectricalSeries

from neurostore.storage.config import StorageConfig


@pytest.fixture
def tmp_storage(tmp_path: Path) -> StorageConfig:
    """Create a temporary storage config."""
    return StorageConfig(base_path=str(tmp_path / "neurostore_data"))


@pytest.fixture
def sample_nwb_path(tmp_path: Path) -> str:
    """Create a synthetic NWB file for testing.

    Contains:
    - 1 electrode group (probe) with 32 electrodes
    - 10 units with random spike times
    - 20 trials with start/stop times and outcome params
    """
    nwb_path = str(tmp_path / "test_session.nwb")

    nwb = NWBFile(
        session_description="Test session for neurostore",
        identifier="test_session_001",
        session_start_time=datetime(2026, 3, 20, 10, 0, 0, tzinfo=ZoneInfo("UTC")),
        experiment_description="Delayed reach task",
        protocol="delayed_reach",
        institution="Test Lab",
        lab="Neural Engineering",
    )

    # Subject
    from pynwb.file import Subject

    nwb.subject = Subject(
        subject_id="monkey_A",
        species="Macaca mulatta",
        age="P5Y",
        sex="M",
    )

    # Device and electrode group
    device = nwb.create_device(name="neuropixels_1", manufacturer="imec")
    electrode_group = nwb.create_electrode_group(
        name="probe0",
        description="Neuropixels probe in M1",
        location="M1",
        device=device,
    )

    # Electrodes (32 channels with x, y positions)
    for i in range(32):
        nwb.add_electrode(
            x=float(i % 2) * 25.0,
            y=float(i) * 20.0,
            z=0.0,
            group=electrode_group,
            location="M1",
        )

    # Units with spike times
    rng = np.random.default_rng(42)
    for unit_idx in range(10):
        n_spikes = rng.integers(100, 500)
        spike_times = np.sort(rng.uniform(0.0, 600.0, size=n_spikes))
        nwb.add_unit(spike_times=spike_times)

    # Trials with heterogeneous params
    nwb.add_trial_column(name="outcome", description="Trial outcome")
    nwb.add_trial_column(name="target_direction", description="Target direction in degrees")

    for trial_idx in range(20):
        start = trial_idx * 30.0
        stop = start + 25.0
        outcome = rng.choice(["hit", "miss", "abort"])
        direction = float(rng.integers(0, 360))
        nwb.add_trial(
            start_time=start,
            stop_time=stop,
            outcome=outcome,
            target_direction=direction,
        )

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
                    [7.0, 8.0, 9.0],
                ],
                dtype=np.float64,
            ),
            timestamps=np.array([0.1, 0.2, 0.3], dtype=np.float64),
            reference_frame="world",
        )
    )

    # Write to file
    with NWBHDF5IO(nwb_path, "w") as io:
        io.write(nwb)

    return nwb_path
