"""Export or restore complaints as JSON.

Usage (from backend/):
    python -m app.scripts.backup export backups/cpgrams.json
    python -m app.scripts.backup import backups/cpgrams.json
    python -m app.scripts.backup import backups/cpgrams.json --replace

The same format is available at GET /officer/export. Run migrations first when
restoring into a fresh Postgres database.
"""
import argparse
import json
from pathlib import Path

from sqlalchemy import delete

from app.db import SessionLocal
from app.models import Complaint
from app.services import backup


def export_complaints(path: Path) -> None:
    with SessionLocal() as db:
        rows = db.query(Complaint).order_by(Complaint.created_at).all()
        payload = backup.export_payload(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"exported {len(rows)} complaints to {path}")


def import_complaints(path: Path, replace: bool = False) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("format") != backup.BACKUP_FORMAT:
        raise SystemExit(f"unsupported backup format: {payload.get('format')!r}")
    items = payload.get("complaints") or []
    with SessionLocal() as db:
        if replace:
            db.execute(delete(Complaint))
        for item in items:
            db.merge(backup.row_from_dict(item))
        db.commit()
    print(f"imported {len(items)} complaints from {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="CPGRAMS complaint backup tool")
    sub = parser.add_subparsers(dest="command", required=True)
    export_parser = sub.add_parser("export", help="write a JSON backup")
    export_parser.add_argument("path", type=Path)
    import_parser = sub.add_parser("import", help="restore a JSON backup")
    import_parser.add_argument("path", type=Path)
    import_parser.add_argument(
        "--replace",
        action="store_true",
        help="delete existing complaints before importing",
    )
    args = parser.parse_args()
    if args.command == "export":
        export_complaints(args.path)
    else:
        import_complaints(args.path, replace=args.replace)


if __name__ == "__main__":
    main()
