"""Extract trial information from NWB file."""

import json

import pyarrow as pa
from pynwb import NWBFile

from neurostore.schemas.trials import TRIALS_SCHEMA


def extract_trials(nwb: NWBFile, session_id: str) -> pa.Table:
    """Extract trial information from NWB trials table.

    Only extracts if the NWB file has a trials table.
    Heterogeneous trial parameters are stored in the params JSONB field.
    Returns an Arrow table matching TRIALS_SCHEMA.
    """
    trials = nwb.trials
    if trials is None or len(trials) == 0:
        return TRIALS_SCHEMA.empty_table()

    n_trials = len(trials)

    trial_ids = [f"trial_{i:04d}" for i in range(n_trials)]
    session_ids = [session_id] * n_trials

    start_times = [float(v) for v in trials["start_time"].data[:]]
    end_times = [float(v) for v in trials["stop_time"].data[:]]

    paradigm = _extract_trial_paradigm(nwb)
    paradigms = [paradigm] * n_trials

    params_list = _extract_trial_params(trials, n_trials)

    return pa.table(
        {
            "trial_id": trial_ids,
            "session_id": session_ids,
            "start_time": start_times,
            "end_time": end_times,
            "paradigm": paradigms,
            "params": params_list,
        },
        schema=TRIALS_SCHEMA,
    )


def _extract_trial_paradigm(nwb: NWBFile) -> str:
    """Extract paradigm name for trials."""
    if nwb.protocol:
        return nwb.protocol
    return "unknown"


def _extract_trial_params(trials: object, n_trials: int) -> list[str]:
    """Extract heterogeneous trial parameters as JSON strings.

    Collects all columns except start_time and stop_time.
    """
    skip_columns = {"start_time", "stop_time", "id"}
    extra_columns = [
        col for col in trials.colnames if col not in skip_columns
    ]

    params_list = []
    for i in range(n_trials):
        params = {}
        for col in extra_columns:
            try:
                value = trials[col].data[i]
                if hasattr(value, "tolist"):
                    value = value.tolist()
                elif hasattr(value, "item"):
                    value = value.item()
                params[col] = value
            except (IndexError, KeyError, TypeError):
                continue
        params_list.append(json.dumps(params))

    return params_list
