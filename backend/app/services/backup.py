"""Complaint backup/restore helpers shared by the API and CLI."""
from datetime import datetime, timezone

from app.models import Complaint

BACKUP_FORMAT = "cpgrams-backup-v1"


def export_row(row: Complaint) -> dict:
    embedding = row.embedding
    if embedding is not None:
        embedding = embedding.tolist() if hasattr(embedding, "tolist") else list(embedding)
    return {
        "complaint_id": row.complaint_id,
        "category_id": row.category_id,
        "subcategory_id": row.subcategory_id,
        "department": row.department,
        "sla_days": row.sla_days,
        "language": row.language,
        "transcript": row.transcript,
        "raw_text": row.raw_text,
        "collected_fields": row.collected_fields,
        "english_summary": row.english_summary,
        "pincode_or_area": row.pincode_or_area,
        "status": row.status,
        "embedding": embedding,
        "primary_complaint_id": row.primary_complaint_id,
        "link_status": row.link_status,
        "linked_complaint_ids": row.linked_complaint_ids,
        "linked_count": row.linked_count,
        "base_priority": row.base_priority,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def export_payload(rows: list[Complaint]) -> dict:
    return {
        "format": BACKUP_FORMAT,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "count": len(rows),
        "complaints": [export_row(row) for row in rows],
    }


def row_from_dict(item: dict) -> Complaint:
    data = dict(item)
    for key in ("created_at", "updated_at"):
        value = data.get(key)
        if isinstance(value, str):
            data[key] = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return Complaint(**data)
