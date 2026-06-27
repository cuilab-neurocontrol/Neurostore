#!/usr/bin/env python3
"""Daily auto-ingestion script for NP_database → neurostore Delta Lake.

Scans NWB source directory for new files, ingests them into Delta Lake,
and logs results. Designed to run via cron on ComputeA6000.

Usage:
    python daily_ingest.py                          # default paths
    python daily_ingest.py --source /path/to/nwbs   # custom source
    python daily_ingest.py --dry-run                 # scan only, no ingestion
    python daily_ingest.py --force                   # overwrite & re-ingest existing data
"""

import argparse
import json
import logging
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from neurostore.ingestion.path_parser import parse_nwb_path
from neurostore.ingestion.pipeline import ingest_session
from neurostore.storage.config import StorageConfig
from neurostore.storage.writer import create_all_tables

ALREADY_INGESTED = "already_ingested"
NO_MATCHING_UNITS = "no_matching_units"


class IngestionStats(TypedDict):
    """Typed statistics for an ingestion run."""

    total: int
    ingested: int
    skipped: int
    failed: int
    errors: list[dict[str, str]]

# --- Configuration ---

DEFAULT_SOURCE = "/AMAX/cuihe_lab/share_rw/NP_database"
DEFAULT_DATA_DIR = "/AMAX/cuihe_lab/share_rw/neurostore/data"
LOG_DIR = "/AMAX/cuihe_lab/share_rw/neurostore/logs"

# NWB files to ingest, in priority order per session directory
# kilosort2.5 files first, consensus as fallback
NWB_TARGETS = [
    # Neucyber (Utah array)
    ("standard_data_bmi.nwb", "kilosort2.5"),
    ("standard_data_manual.nwb", "kilosort2.5"),
    ("standard_data_no_sort_bmi.nwb", "consensus"),
    ("standard_data_no_sort_manual.nwb", "consensus"),
    # Neuropixels — kilosort4
    ("standard_data_np_sort.nwb", None),
    ("standard_data_np.nwb", None),
    ("standard_data.nwb", "kilosort4"),
]

# Behavior-only files (no sorter filter needed)
NWB_BEHAVIOR_TARGETS = [
    "standard_data_bhv_bmi.nwb",
    "standard_data_bhv_manual.nwb",
    "continuous_behavior_manual.nwb",
]


@dataclass(frozen=True)
class ScanResult:
    """Result of scanning a source directory."""

    nwb_path: str
    sorter_filter: str | None


def setup_logging(log_dir: str) -> logging.Logger:
    """Set up file + console logging with daily rotation."""
    logger = logging.getLogger("daily_ingest")
    if logger.handlers:
        return logger

    os.makedirs(log_dir, exist_ok=True)
    today = datetime.now(tz=timezone.utc).strftime("%Y%m%d")
    log_file = os.path.join(log_dir, f"ingest_{today}.log")

    logger.setLevel(logging.INFO)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    return logger


def scan_nwb_files(source_dir: str) -> list[ScanResult]:
    """Recursively scan source directory for NWB files to ingest.

    Walks all `formatted_data/` subdirectories and collects NWB files
    matching known naming patterns.

    Returns list sorted by path for deterministic processing order.
    """
    results: list[ScanResult] = []
    source = Path(source_dir).resolve()

    if not source.exists():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")

    for formatted_dir in sorted(source.rglob("formatted_data")):
        if not formatted_dir.is_dir():
            continue

        # Spike + unit files (with sorter filter)
        for filename, sorter in NWB_TARGETS:
            nwb_path = formatted_dir / filename
            if nwb_path.exists():
                results.append(ScanResult(str(nwb_path), sorter))

        # Behavior-only files (no sorter filter)
        for filename in NWB_BEHAVIOR_TARGETS:
            nwb_path = formatted_dir / filename
            if nwb_path.exists():
                results.append(ScanResult(str(nwb_path), None))

    return results


def run_ingestion(
    config: StorageConfig,
    targets: list[ScanResult],
    logger: logging.Logger,
    dry_run: bool = False,
    force: bool = False,
) -> IngestionStats:
    """Ingest all target NWB files and return summary statistics.

    If ``force`` is True, existing data for each session is deleted and
    re-ingested instead of being skipped.
    """
    stats: IngestionStats = {"total": len(targets), "ingested": 0, "skipped": 0, "failed": 0, "errors": []}

    logger.info("=" * 60)
    logger.info("Starting daily ingestion: %d files to process", len(targets))
    logger.info("=" * 60)

    for i, target in enumerate(targets, 1):
        logger.info("[%d/%d] %s (sorter=%s)", i, stats["total"], target.nwb_path, target.sorter_filter)

        if dry_run:
            meta = parse_nwb_path(target.nwb_path)
            logger.info("  [DRY RUN] Would ingest: %s → %s", target.nwb_path, meta.session_id)
            continue

        t0 = time.monotonic()
        result = ingest_session(config, target.nwb_path, sorter_filter=target.sorter_filter, force=force)
        elapsed = time.monotonic() - t0

        if result.success and result.error == ALREADY_INGESTED:
            stats["skipped"] += 1
            logger.info("  SKIPPED (already ingested) [%.1fs]", elapsed)
        elif result.success and result.error == NO_MATCHING_UNITS:
            stats["skipped"] += 1
            logger.info("  SKIPPED (no ks4/ks2.5/consensus units) [%.1fs]", elapsed)
        elif result.success:
            stats["ingested"] += 1
            counts_str = ", ".join(f"{k}={v}" for k, v in sorted(result.row_counts.items()) if v > 0)
            logger.info("  OK: %s [%.1fs]", counts_str, elapsed)
        else:
            stats["failed"] += 1
            stats["errors"].append({"file": target.nwb_path, "error": result.error})
            logger.error("  FAILED: %s [%.1fs]", result.error, elapsed)

    return stats


def save_report(stats: IngestionStats, log_dir: str) -> str:
    """Save ingestion summary as JSON report."""
    now = datetime.now(tz=timezone.utc)
    report_path = os.path.join(log_dir, f"report_{now.strftime('%Y%m%d_%H%M%S')}.json")

    report: dict = {
        "timestamp": now.isoformat(),
        **stats,
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily NWB auto-ingestion for neurostore")
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="NWB source directory")
    parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR, help="Delta Lake data directory")
    parser.add_argument("--log-dir", default=LOG_DIR, help="Log output directory")
    parser.add_argument("--dry-run", action="store_true", help="Scan only, no ingestion")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing data and re-ingest sessions instead of skipping them",
    )
    args = parser.parse_args()

    logger = setup_logging(args.log_dir)
    logger.info("Source: %s", args.source)
    logger.info("Data dir: %s", args.data_dir)
    if args.force:
        logger.info("Force mode: existing sessions will be overwritten and re-ingested")

    config = StorageConfig(base_path=args.data_dir)

    # Ensure all tables exist
    if not args.dry_run:
        try:
            create_all_tables(config)
        except Exception as e:
            logger.error("Failed to initialize tables: %s", e)
            sys.exit(1)

    # Scan for NWB files
    try:
        targets = scan_nwb_files(args.source)
    except FileNotFoundError as e:
        logger.error(str(e))
        sys.exit(1)

    if not targets:
        logger.info("No NWB files found in %s", args.source)
        sys.exit(0)

    logger.info("Found %d NWB files", len(targets))

    # Run ingestion
    t_start = time.monotonic()
    stats = run_ingestion(config, targets, logger, dry_run=args.dry_run, force=args.force)
    total_time = time.monotonic() - t_start

    # Summary
    logger.info("=" * 60)
    logger.info(
        "Done in %.1fs — ingested: %d, skipped: %d, failed: %d",
        total_time,
        stats["ingested"],
        stats["skipped"],
        stats["failed"],
    )

    if stats["errors"]:
        logger.warning("Failed files:")
        for err in stats["errors"]:
            logger.warning("  %s: %s", err["file"], err["error"])

    # Save report
    if not args.dry_run:
        try:
            report_path = save_report(stats, args.log_dir)
            logger.info("Report saved: %s", report_path)
        except OSError as e:
            logger.warning("Could not save JSON report: %s", e)

    # Exit with error code if any failures
    sys.exit(1 if stats["failed"] > 0 else 0)


if __name__ == "__main__":
    main()
