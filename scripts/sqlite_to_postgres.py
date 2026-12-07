"""Copy the school's SQLite database into an empty PostgreSQL database (P9-01).

    cd backend
    DATABASE_URL=postgresql://user:pass@host/db uv run alembic upgrade head
    uv run python ../scripts/sqlite_to_postgres.py sqlite:///./sayeq.db postgresql://user:pass@host/db

Prints each table's row count in both databases and the control totals, and exits with 1
without writing anything if the target is not ready or anything does not match.
See docs/POSTGRES_MIGRATION.md.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.dbcopy import CopyError, copy_urls


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source", help="SQLite URL, e.g. sqlite:///./sayeq.db")
    parser.add_argument("target", help="PostgreSQL URL, already at `alembic upgrade head`")
    args = parser.parse_args()
    try:
        report = copy_urls(args.source, args.target)
    except CopyError as error:
        sys.stderr.write(f"Nothing was copied: {error}\n")
        return 1
    width = max(len(name) for name in report.counts)
    sys.stdout.write(f"Copied at revision {report.revision}.\n")
    for name, (source, target) in report.counts.items():
        sys.stdout.write(f"  {name:<{width}}  {source:>8}  {target:>8}\n")
    sys.stdout.write("Control totals:\n")
    for label, (source, target) in report.totals.items():
        sys.stdout.write(f"  {label:<{width}}  {source:>12}  {target:>12}\n")
    sys.stdout.write(
        "Every count and total matches; id sequences are set past the largest copied id.\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
