"""
One-shot migration helper: dump the current Supabase watchlist as CSV so it
can be pasted into the new Google Sheet. Run once during the migration; not
needed thereafter.

Usage:
    python scripts/export_watchlist_csv.py > watchlist.csv

The output has a header row matching the Sheet schema:
    vendor_name, category, notes, priority, active
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from agent import db  # noqa: E402


def main() -> None:
    rows = (
        db.get_client()
        .table("watchlist")
        .select("vendor_name, category, notes, priority, active")
        .order("priority", desc=True)
        .execute()
        .data
    )

    writer = csv.writer(sys.stdout)
    writer.writerow(["vendor_name", "category", "notes", "priority", "active"])
    for row in rows:
        writer.writerow(
            [
                row.get("vendor_name", ""),
                row.get("category", ""),
                row.get("notes", ""),
                row.get("priority", 3),
                "TRUE" if row.get("active", True) else "FALSE",
            ]
        )


if __name__ == "__main__":
    main()
