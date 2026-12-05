from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.knowledge import loader
from app.models import Complaint

router = APIRouter()

STATUS_LABELS = {"filed": "Filed", "in_progress": "In progress", "resolved": "Resolved"}
STATUS_ORDER = {"filed": 0, "in_progress": 1, "resolved": 2}
STATUS_STEPS = [
    ("filed", "Filed"),
    ("in_progress", "In progress"),
    ("resolved", "Resolved"),
]


class TimelineStep(BaseModel):
    key: str
    label: str
    complete: bool
    current: bool


class ComplaintStatusResponse(BaseModel):
    complaint_id: str
    category_id: str
    category_name: str
    subcategory_id: str | None
    subcategory_name: str | None
    department: str
    sla_days: int
    status: str
    status_label: str
    language: str
    created_at: str
    updated_at: str
    expected_resolution_date: str
    days_waiting: int
    is_overdue: bool
    timeline: list[TimelineStep]


@router.get("/complaints/{complaint_id}", response_model=ComplaintStatusResponse)
def get_complaint_status(complaint_id: str, db: Session = Depends(get_db)):
    row = db.get(Complaint, complaint_id.strip().upper())
    if row is None:
        raise HTTPException(status_code=404, detail="complaint not found")

    now = datetime.now(timezone.utc)
    created = row.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    updated = row.updated_at
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    days_waiting = max((now - created).days, 0)
    expected = created + timedelta(days=row.sla_days)
    is_overdue = row.status != "resolved" and now > expected
    current_order = STATUS_ORDER.get(row.status, 0)

    return {
        "complaint_id": row.complaint_id,
        "category_id": row.category_id,
        "category_name": loader.category_name(row.category_id),
        "subcategory_id": row.subcategory_id,
        "subcategory_name": loader.subcategory_name(row.category_id, row.subcategory_id),
        "department": row.department,
        "sla_days": row.sla_days,
        "status": row.status,
        "status_label": STATUS_LABELS.get(row.status, row.status.replace("_", " ").title()),
        "language": row.language,
        "created_at": created.isoformat(),
        "updated_at": updated.isoformat(),
        "expected_resolution_date": expected.date().isoformat(),
        "days_waiting": days_waiting,
        "is_overdue": is_overdue,
        "timeline": [
            {
                "key": key,
                "label": label,
                "complete": current_order >= index,
                "current": row.status == key,
            }
            for index, (key, label) in enumerate(STATUS_STEPS)
        ],
    }
