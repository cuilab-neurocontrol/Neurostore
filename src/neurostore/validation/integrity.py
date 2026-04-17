"""Round-trip validation: compare ingested Delta Lake data against source NWB."""

import logging
from dataclasses import dataclass, field

import numpy as np
from pynwb import NWBHDF5IO

from neurostore.storage.config import StorageConfig
from neurostore.storage.reader import read_table

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CheckResult:
    """Result of a single validation check."""

    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class ValidationReport:
    """Immutable validation report."""

    session_id: str
    source_nwb: str
    checks: tuple[CheckResult, ...]
    all_passed: bool


def validate_round_trip(
    config: StorageConfig, nwb_path: str, session_id: str
) -> ValidationReport:
    """Validate that ingested data matches the source NWB file.

    Checks:
    - Session metadata exists
    - Spike count per unit matches
    - Spike timestamps match (numpy allclose)
    - Trial count matches
    - Channel count matches
    """
    checks: list[CheckResult] = []

    try:
        with NWBHDF5IO(nwb_path, "r") as io:
            nwb = io.read()

            checks.append(_check_session_exists(config, session_id))
            checks.append(_check_spike_counts(config, nwb, session_id))
            checks.append(_check_spike_timestamps(config, nwb, session_id))
            checks.append(_check_trial_count(config, nwb, session_id))
            checks.append(_check_channel_count(config, nwb, session_id))

    except Exception as e:
        checks.append(CheckResult("file_open", False, f"Failed to open NWB: {e}"))

    all_passed = all(c.passed for c in checks)
    result_checks = tuple(checks)

    return ValidationReport(
        session_id=session_id,
        source_nwb=nwb_path,
        checks=result_checks,
        all_passed=all_passed,
    )


def _check_session_exists(config: StorageConfig, session_id: str) -> CheckResult:
    """Check that the session was ingested."""
    try:
        table = read_table(
            config, "sessions", filters=[("session_id", "=", session_id)]
        )
        if table.num_rows == 1:
            return CheckResult("session_exists", True, "Session found in Delta Lake")
        return CheckResult(
            "session_exists", False, f"Expected 1 row, found {table.num_rows}"
        )
    except Exception as e:
        return CheckResult("session_exists", False, str(e))


def _check_spike_counts(config, nwb, session_id: str) -> CheckResult:
    """Check that total spike count matches between NWB and Delta Lake."""
    try:
        nwb_total = 0
        if nwb.units is not None:
            for i in range(len(nwb.units)):
                nwb_total += len(nwb.units["spike_times"][i])

        dl_table = read_table(
            config, "spikes", filters=[("session_id", "=", session_id)]
        )
        dl_total = dl_table.num_rows

        if nwb_total == dl_total:
            return CheckResult(
                "spike_counts", True, f"Spike count matches: {nwb_total}"
            )
        return CheckResult(
            "spike_counts", False,
            f"NWB has {nwb_total} spikes, Delta Lake has {dl_total}",
        )
    except Exception as e:
        return CheckResult("spike_counts", False, str(e))


def _check_spike_timestamps(config, nwb, session_id: str) -> CheckResult:
    """Check that spike timestamps match between NWB and Delta Lake."""
    try:
        if nwb.units is None or len(nwb.units) == 0:
            return CheckResult("spike_timestamps", True, "No spikes to check")

        # Check first unit only for efficiency
        nwb_times = np.asarray(nwb.units["spike_times"][0], dtype=np.float64)

        dl_table = read_table(
            config,
            "spikes",
            columns=["timestamp"],
            filters=[
                ("session_id", "=", session_id),
                ("unit_id", "=", 0),
            ],
        )
        dl_times = dl_table.column("timestamp").to_numpy()
        dl_times = np.sort(dl_times)

        if len(nwb_times) != len(dl_times):
            return CheckResult(
                "spike_timestamps", False,
                f"Unit 0: NWB has {len(nwb_times)}, DL has {len(dl_times)} spikes",
            )

        if np.allclose(nwb_times, dl_times, atol=1e-10):
            return CheckResult(
                "spike_timestamps", True,
                f"Unit 0 timestamps match ({len(nwb_times)} spikes)",
            )

        max_diff = float(np.max(np.abs(nwb_times - dl_times)))
        return CheckResult(
            "spike_timestamps", False,
            f"Unit 0 timestamps differ, max diff: {max_diff:.2e}",
        )
    except Exception as e:
        return CheckResult("spike_timestamps", False, str(e))


def _check_trial_count(config, nwb, session_id: str) -> CheckResult:
    """Check that trial count matches."""
    try:
        nwb_count = len(nwb.trials) if nwb.trials is not None else 0

        try:
            dl_table = read_table(
                config, "trials", filters=[("session_id", "=", session_id)]
            )
            dl_count = dl_table.num_rows
        except FileNotFoundError:
            dl_count = 0

        if nwb_count == dl_count:
            return CheckResult(
                "trial_count", True, f"Trial count matches: {nwb_count}"
            )
        return CheckResult(
            "trial_count", False,
            f"NWB has {nwb_count} trials, Delta Lake has {dl_count}",
        )
    except Exception as e:
        return CheckResult("trial_count", False, str(e))


def _check_channel_count(config, nwb, session_id: str) -> CheckResult:
    """Check that channel count matches."""
    try:
        nwb_count = len(nwb.electrodes) if nwb.electrodes is not None else 0

        try:
            dl_table = read_table(
                config, "channels", filters=[("session_id", "=", session_id)]
            )
            dl_count = dl_table.num_rows
        except FileNotFoundError:
            dl_count = 0

        if nwb_count == dl_count:
            return CheckResult(
                "channel_count", True, f"Channel count matches: {nwb_count}"
            )
        return CheckResult(
            "channel_count", False,
            f"NWB has {nwb_count} channels, Delta Lake has {dl_count}",
        )
    except Exception as e:
        return CheckResult("channel_count", False, str(e))
