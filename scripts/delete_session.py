"""Delete neurostore sessions by filter.

Examples:
    # preview all Max sessions
    python delete_session.py --subject Max --dry-run

    # delete all Max + Interception sessions (with confirmation)
    python delete_session.py --subject Max --paradigm Interception

    # delete a specific date's sessions, no prompt
    python delete_session.py --subject Max --date 260411 --yes

    # delete by exact session_id
    python delete_session.py --session-id Max_260411_NPInterception_001

    # delete by substring match on session_id
    python delete_session.py --contains NPInterception
"""
import argparse
import sys

import polars as pl
from deltalake import DeltaTable

from neurostore.storage.catalog import Catalog
from neurostore.storage.config import StorageConfig
from neurostore.storage.writer import delete_session

DEFAULT_BASE_PATH = "/AMAX/cuihe_lab/share_rw/neurostore/data"


def build_filter_expr(args: argparse.Namespace) -> pl.Expr | None:
    """Build a polars filter expression from CLI args. Returns None if no filters."""
    conds: list[pl.Expr] = []

    if args.session_id:
        conds.append(pl.col("session_id") == args.session_id)
    if args.subject:
        conds.append(pl.col("subject") == args.subject)
    if args.paradigm:
        conds.append(pl.col("paradigm") == args.paradigm)
    if args.date:
        # session_id format: {subject}_{date}_{paradigm}_{number}_{control_mode}
        # match the `_{date}_` segment
        conds.append(pl.col("session_id").str.contains(f"_{args.date}_"))
    if args.control_mode:
        conds.append(pl.col("session_id").str.ends_with(f"_{args.control_mode}"))
    if args.contains:
        conds.append(pl.col("session_id").str.contains(args.contains))

    if not conds:
        return None

    expr = conds[0]
    for c in conds[1:]:
        expr = expr & c
    return expr


def find_sessions(config: StorageConfig, args: argparse.Namespace) -> pl.DataFrame:
    cat = Catalog(config)
    sessions = cat.sessions()
    expr = build_filter_expr(args)
    if expr is not None:
        sessions = sessions.filter(expr)
    return sessions


def confirm(prompt: str) -> bool:
    try:
        ans = input(prompt).strip().lower()
    except EOFError:
        return False
    return ans in {"y", "yes"}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Delete neurostore sessions matching filter criteria.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--base-path", default=DEFAULT_BASE_PATH,
                        help=f"Neurostore data root (default: {DEFAULT_BASE_PATH})")
    parser.add_argument("--subject", help="Filter by subject, e.g. Max")
    parser.add_argument("--paradigm", help="Filter by paradigm, e.g. Interception")
    parser.add_argument("--date", help="Filter by date token in session_id, e.g. 260411")
    parser.add_argument("--control-mode", help="Filter by control_mode suffix, e.g. bmi/np/manual")
    parser.add_argument("--session-id", help="Exact session_id match")
    parser.add_argument("--contains", help="Substring match on session_id")
    parser.add_argument("--dry-run", action="store_true",
                        help="Only list matched sessions; do not delete")
    parser.add_argument("--yes", "-y", action="store_true",
                        help="Skip confirmation prompt")
    args = parser.parse_args()

    if not any([args.subject, args.paradigm, args.date, args.control_mode,
                args.session_id, args.contains]):
        parser.error("provide at least one filter (e.g. --subject Max)")

    config = StorageConfig(base_path=args.base_path)
    matched = find_sessions(config, args)

    if len(matched) == 0:
        print("no matching sessions.")
        return 0

    print(f"matched {len(matched)} session(s):")
    print(matched.select(["session_id", "subject", "paradigm", "date",
                          "n_channels", "duration"]))

    if args.dry_run:
        print("[dry-run] nothing deleted.")
        return 0

    if not args.yes:
        if not confirm(f"delete these {len(matched)} session(s)? [y/N] "):
            print("aborted.")
            return 1

    failed: list[tuple[str, str]] = []
    for sid in matched["session_id"].to_list():
        try:
            delete_session(config, sid)
            print(f"  deleted: {sid}")
        except Exception as e:
            failed.append((sid, str(e)))
            print(f"  FAILED:  {sid} -- {e}")

    print(f"\ndone. deleted={len(matched) - len(failed)}, failed={len(failed)}")
    return 0 if not failed else 2


if __name__ == "__main__":
    sys.exit(main())
