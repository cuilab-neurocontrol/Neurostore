"""Parse metadata from NWB file paths.

Supported path structures:

  4-level (Neucyber):
    /.../share_rw/{dataset}/{subject}/{category}/{date}_{paradigm}_{number}/formatted_data/{nwb_file}

  3-level (Neuropixels):
    /.../share_rw/{dataset}/{subject}/{date}_{paradigm}_{number}/formatted_data/{nwb_file}

NWB filename convention:
    standard_data_bmi.nwb              → control_mode=bmi, sorter=kilosort2.5
    standard_data_no_sort_bmi.nwb      → control_mode=bmi, sorter=consensus
    standard_data_manual.nwb           → control_mode=manual, sorter=kilosort2.5
    standard_data_no_sort_manual.nwb   → control_mode=manual, sorter=consensus
    standard_data_bhv_bmi.nwb          → behavior-only file (bmi)
    continuous_behavior_manual.nwb     → behavior-only file (manual)
    standard_data_np.nwb               → control_mode=np (Neuropixels)
    neural_data.nwb                    → control_mode=np (Neuropixels, raw)
"""

import os
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class PathMetadata:
    """Immutable metadata parsed from NWB file path.

    Fields default to ``None``, meaning "not specified".  This allows callers
    to construct *partial* instances for use as overrides::

        PathMetadata(subject="Max", dataset="Blackrock")

    ``parse_nwb_path`` always returns a fully-populated instance (no ``None``).
    """

    dataset: str | None = None
    subject: str | None = None
    category: str | None = None
    date: str | None = None
    paradigm: str | None = None
    session_number: str | None = None
    control_mode: str | None = None  # 'bmi', 'manual', or 'np'
    session_id: str | None = None


def parse_nwb_path(
    nwb_path: str,
    overrides: PathMetadata | None = None,
) -> PathMetadata:
    """Parse metadata from an NWB file path, optionally merging with overrides.

    Supports both 4-level (Neucyber) and 3-level (Neuropixels) path structures.
    Detects the structure by checking whether the level above session_dir
    looks like a date-prefixed session directory (3-level) or a category name (4-level).

    Args:
        nwb_path: Path to the NWB file.
        overrides: Optional PathMetadata whose non-``None`` fields override
            parsed values.  Overrides are applied **before** ``session_id``
            construction, so the resulting ``session_id`` reflects overridden
            fields.  If ``overrides.session_id`` is explicitly set, it is used
            as-is.

    Returns:
        PathMetadata with all fields populated (no ``None`` values).
    """
    parsed = _parse_path_raw(nwb_path)

    if overrides is None:
        return parsed

    # Apply overrides: non-None fields win over parsed values
    dataset = overrides.dataset if overrides.dataset is not None else parsed.dataset
    subject = overrides.subject if overrides.subject is not None else parsed.subject
    category = overrides.category if overrides.category is not None else parsed.category
    date = overrides.date if overrides.date is not None else parsed.date
    paradigm = overrides.paradigm if overrides.paradigm is not None else parsed.paradigm
    session_number = overrides.session_number if overrides.session_number is not None else parsed.session_number
    control_mode = overrides.control_mode if overrides.control_mode is not None else parsed.control_mode

    # session_id: use override if provided, otherwise construct from merged fields
    if overrides.session_id is not None:
        session_id = overrides.session_id
    else:
        session_id = f"{subject}_{date}_{paradigm}_{session_number}"

    return PathMetadata(
        dataset=dataset,
        subject=subject,
        category=category,
        date=date,
        paradigm=paradigm,
        session_number=session_number,
        control_mode=control_mode,
        session_id=session_id,
    )


def _parse_path_raw(nwb_path: str) -> PathMetadata:
    """Parse metadata from path without applying overrides."""
    parts = nwb_path.replace("\\", "/").split("/")

    # Find 'formatted_data' anchor and work backwards
    try:
        fmt_idx = parts.index("formatted_data")
    except ValueError:
        return _fallback(nwb_path)

    if fmt_idx < 3:
        return _fallback(nwb_path)

    session_dir = parts[fmt_idx - 1]  # e.g. "260326_NPCenterOut_001"
    date, paradigm, session_number = _parse_session_dir(session_dir)
    control_mode = _parse_control_mode(nwb_path)

    # Detect 4-level vs 3-level by counting levels from 'share_rw' anchor.
    # 4-level: share_rw/{dataset}/{subject}/{category}/{session_dir}/formatted_data/
    #   → fmt_idx - share_rw_idx == 5
    # 3-level: share_rw/{dataset}/{subject}/{session_dir}/formatted_data/
    #   → fmt_idx - share_rw_idx == 4
    try:
        share_idx = parts.index("share_rw")
        depth = fmt_idx - share_idx
    except ValueError:
        # No share_rw anchor — fall back to checking if level above session_dir
        # contains underscore (category names like "Brain_control" do,
        # subject names like "Max" typically don't)
        share_idx = -1
        level_above = parts[fmt_idx - 2] if fmt_idx >= 3 else ""
        depth = 5 if "_" in level_above else 4

    if depth >= 5 and fmt_idx >= 4:
        # 4-level: dataset/subject/category/session_dir
        category = parts[fmt_idx - 2]
        subject = parts[fmt_idx - 3]
        dataset = parts[fmt_idx - 4]
    elif fmt_idx >= 3:
        # 3-level: dataset/subject/session_dir (no category)
        category = ""
        subject = parts[fmt_idx - 2]
        dataset = parts[fmt_idx - 3]
    else:
        return _fallback(nwb_path)

    session_id = f"{subject}_{date}_{paradigm}_{session_number}_{control_mode}"

    return PathMetadata(
        dataset=dataset,
        subject=subject,
        category=category,
        date=date,
        paradigm=paradigm,
        session_number=session_number,
        control_mode=control_mode,
        session_id=session_id,
    )


def _parse_session_dir(session_dir: str) -> tuple[str, str, str]:
    """Parse session directory name like '20260321_Interception_001'.

    Returns (date, paradigm, number).
    """
    # Standard: 20260321_Interception_001 or 260321_Interception_001
    match = re.match(r"^(\d{6,8})_(.+?)_(\d+)$", session_dir)
    if match:
        return match.group(1), match.group(2), match.group(3)

    # No number suffix: 20250429_centeroutBC0 or 250429_centeroutBC0
    match = re.match(r"^(\d{6,8})_(.+)$", session_dir)
    if match:
        return match.group(1), match.group(2), "001"

    # Fallback
    parts = session_dir.split("_")
    if len(parts) >= 2:
        return parts[0], "_".join(parts[1:]), "001"

    return session_dir, "unknown", "001"


def _parse_control_mode(nwb_path: str) -> str:
    """Determine control mode from NWB filename.

    Returns 'bmi', 'manual', or 'np' (Neuropixels).
    """
    basename = os.path.basename(nwb_path).lower()
    if "manual" in basename:
        return "manual"
    if "_np" in basename or basename == "neural_data.nwb":
        return "np"
    return "bmi"


def _fallback(nwb_path: str) -> PathMetadata:
    """Fallback when path doesn't match expected structure."""
    basename = os.path.splitext(os.path.basename(nwb_path))[0]
    control_mode = _parse_control_mode(nwb_path)
    return PathMetadata(
        dataset="unknown",
        subject="unknown",
        category="unknown",
        date="unknown",
        paradigm="unknown",
        session_number="001",
        control_mode=control_mode,
        session_id=basename,
    )
