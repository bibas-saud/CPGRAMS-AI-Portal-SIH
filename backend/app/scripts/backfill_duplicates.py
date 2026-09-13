"""Re-run duplicate detection over already-filed complaints (Section 7 retroactively).

Only links complaints that have no primary yet — never re-links or unlinks.
Rows are processed oldest-first so earlier filings become the canonical primary,
matching filing-time behavior.

Usage:
    python -m app.scripts.backfill_duplicates          # dry run: report would-be links
    python -m app.scripts.backfill_duplicates --apply  # write the links
"""
import argparse

from app.db import SessionLocal
from app.models import Complaint
from app.services import duplicate_detector


def backfill(apply: bool = False) -> list[tuple[str, str, float]]:
    links: list[tuple[str, str, float]] = []
    with SessionLocal() as db:
        rows = (
            db.query(Complaint)
            .order_by(Complaint.created_at.asc())
            .all()
        )
        # Only rows that look like freshly-filed unlinked complaints need a
        # primary. A row that already IS a primary (linked_count > 0) or one
        # already linked must never be re-processed — doing so let a primary
        # match its own cluster member and link to itself.
        for row in rows:
            if row.embedding is None or row.primary_complaint_id is not None or row.linked_count > 0:
                continue
            match, distance = duplicate_detector.find_primary_for(
                db,
                row.category_id,
                row.embedding,
                row.pincode_or_area,
                exclude_id=row.complaint_id,
            )
            if match is None:
                continue
            primary_id = match.primary_complaint_id or match.complaint_id
            if primary_id == row.complaint_id:
                continue  # never link a complaint to itself
            links.append((row.complaint_id, primary_id, distance))
            if apply:
                duplicate_detector.link_to_primary(db, row, match)
        if apply:
            db.commit()
    return links


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backfill duplicate links on existing complaints")
    parser.add_argument("--apply", action="store_true", help="actually write the links (default: dry run)")
    args = parser.parse_args()

    found = backfill(apply=args.apply)
    mode = "APPLIED" if args.apply else "DRY RUN"
    print(f"{mode}: {len(found)} link(s)")
    for new_id, primary_id, dist in found:
        print(f"  {new_id} -> primary {primary_id} (cosine distance {dist:.3f})")
