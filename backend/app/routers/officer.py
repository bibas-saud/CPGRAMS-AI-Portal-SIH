from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Complaint
from app.services.priority_engine import compute_live_priority

# No auth on /officer/* — deliberate for the closed-room hackathon demo (Section 9).
router = APIRouter(prefix="/officer")

STATUS_ORDER = {"filed": 0, "in_progress": 1, "resolved": 2}


class OfficerListItem(BaseModel):
    complaint_id: str
    category_id: str
    subcategory_id: str | None
    department: str
    pincode_or_area: str | None
    language: str
    days_waiting: int
    linked_count: int
    base_priority: float
    live_priority: float
    ai_summary_en: str
    status: str
    possibly_related: bool
    created_at: str


class OfficerComplaintDetail(BaseModel):
    complaint_id: str
    category_id: str
    subcategory_id: str | None
    department: str
    sla_days: int
    language: str
    transcript: list[dict]
    collected_fields: dict
    english_summary: str
    pincode_or_area: str | None
    status: str
    base_priority: float
    live_priority: float
    days_waiting: int
    primary_complaint_id: str | None
    possibly_related: bool
    linked_complaint_ids: list[str]
    created_at: str
    updated_at: str


class LinkedComplaintBrief(BaseModel):
    complaint_id: str
    language: str
    status: str
    created_at: str


class StatusUpdateRequest(BaseModel):
    status: Literal["filed", "in_progress", "resolved"]


class StatusUpdateResponse(BaseModel):
    complaint_id: str
    status: str


def _days_waiting(created_at, now: datetime) -> int:
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return max((now - created_at).days, 0)


@router.get("/complaints", response_model=list[OfficerListItem])
def list_complaints(
    department: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(Complaint)
    if department:
        query = query.filter(Complaint.department == department)
    now = datetime.now(timezone.utc)
    scored = [
        (compute_live_priority(row, now=now), row)
        for row in query.all()
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [
        {
            "complaint_id": row.complaint_id,
            "category_id": row.category_id,
            "subcategory_id": row.subcategory_id,
            "department": row.department,
            "pincode_or_area": row.pincode_or_area,
            "language": row.language,
            "days_waiting": _days_waiting(row.created_at, now),
            "linked_count": row.linked_count,
            "base_priority": row.base_priority,
            "live_priority": live,
            "ai_summary_en": row.english_summary,
            "status": row.status,
            "possibly_related": row.primary_complaint_id is not None,
            "created_at": row.created_at.isoformat(),
        }
        for live, row in scored[:limit]
    ]


@router.get("/complaints/{complaint_id}", response_model=OfficerComplaintDetail)
def complaint_detail(complaint_id: str, db: Session = Depends(get_db)):
    row = db.get(Complaint, complaint_id)
    if row is None:
        raise HTTPException(status_code=404, detail="complaint not found")
    now = datetime.now(timezone.utc)
    linked_ids = list(row.linked_complaint_ids or [])
    return {
        "complaint_id": row.complaint_id,
        "category_id": row.category_id,
        "subcategory_id": row.subcategory_id,
        "department": row.department,
        "sla_days": row.sla_days,
        "language": row.language,
        "transcript": row.transcript,
        "collected_fields": row.collected_fields,
        "english_summary": row.english_summary,
        "pincode_or_area": row.pincode_or_area,
        "status": row.status,
        "base_priority": row.base_priority,
        "live_priority": compute_live_priority(row, now=now),
        "days_waiting": _days_waiting(row.created_at, now),
        "primary_complaint_id": row.primary_complaint_id,
        "possibly_related": row.primary_complaint_id is not None,
        "linked_complaint_ids": linked_ids,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


@router.get("/complaints/{complaint_id}/linked", response_model=list[LinkedComplaintBrief])
def complaint_linked(complaint_id: str, db: Session = Depends(get_db)):
    row = db.get(Complaint, complaint_id)
    if row is None:
        raise HTTPException(status_code=404, detail="complaint not found")
    linked_ids = list(row.linked_complaint_ids or [])
    linked_rows = (
        db.query(Complaint).filter(Complaint.complaint_id.in_(linked_ids)).all()
        if linked_ids else []
    )
    return [
        {
            "complaint_id": r.complaint_id,
            "language": r.language,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in linked_rows
    ]


@router.patch("/complaints/{complaint_id}/status", response_model=StatusUpdateResponse)
def update_status(complaint_id: str, body: StatusUpdateRequest, db: Session = Depends(get_db)):
    row = db.get(Complaint, complaint_id)
    if row is None:
        raise HTTPException(status_code=404, detail="complaint not found")
    if STATUS_ORDER[body.status] < STATUS_ORDER[row.status]:
        raise HTTPException(
            status_code=409,
            detail=f"cannot move status backward from '{row.status}' to '{body.status}'",
        )
    row.status = body.status
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"complaint_id": row.complaint_id, "status": row.status}
