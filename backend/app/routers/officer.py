from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import require_officer
from app.db import get_db
from app.knowledge import loader
from app.models import Complaint
from app.services import backup
from app.services.priority_engine import compute_live_priority

# Every officer route is protected by the shared passcode. The auth check itself
# lives on a separate router so the frontend can distinguish 401 from 503.
auth_router = APIRouter(prefix="/officer")
router = APIRouter(prefix="/officer", dependencies=[Depends(require_officer)])


@auth_router.get("/auth")
def check_officer_auth(_: None = Depends(require_officer)):
    return {"ok": True}

STATUS_ORDER = {"filed": 0, "in_progress": 1, "resolved": 2}


class OfficerListItem(BaseModel):
    complaint_id: str
    category_id: str
    category_name: str
    subcategory_id: str | None
    subcategory_name: str | None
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
    link_status: str | None
    created_at: str


class OfficerComplaintDetail(BaseModel):
    complaint_id: str
    category_id: str
    category_name: str
    subcategory_id: str | None
    subcategory_name: str | None
    department: str
    sla_days: int
    language: str
    transcript: list[dict]
    collected_fields: dict
    field_labels: dict[str, str]
    english_summary: str
    pincode_or_area: str | None
    status: str
    base_priority: float
    live_priority: float
    days_waiting: int
    primary_complaint_id: str | None
    possibly_related: bool
    link_status: str | None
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


class OfficerStats(BaseModel):
    total: int
    filed: int
    in_progress: int
    resolved: int
    high_priority: int
    linked: int


@router.get("/export")
def export_complaints(db: Session = Depends(get_db)):
    """Download all complaints (including embeddings) for backup/migration.

    Useful before the free Render Postgres 30-day expiry. Restore with
    `python -m app.scripts.backup import <file>`.
    """
    rows = db.query(Complaint).order_by(Complaint.created_at).all()
    return backup.export_payload(rows)


@router.get("/departments", response_model=list[str])
def list_departments(db: Session = Depends(get_db)):
    rows = db.query(Complaint.department).distinct().order_by(Complaint.department).all()
    return [row[0] for row in rows if row[0]]


@router.get("/stats", response_model=OfficerStats)
def dashboard_stats(db: Session = Depends(get_db)):
    rows = db.query(Complaint).all()
    now = datetime.now(timezone.utc)
    return {
        "total": len(rows),
        "filed": sum(1 for row in rows if row.status == "filed"),
        "in_progress": sum(1 for row in rows if row.status == "in_progress"),
        "resolved": sum(1 for row in rows if row.status == "resolved"),
        "high_priority": sum(
            1 for row in rows if compute_live_priority(row, now=now) >= 20
        ),
        "linked": sum(row.linked_count for row in rows),
    }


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
            "category_name": loader.category_name(row.category_id),
            "subcategory_id": row.subcategory_id,
            "subcategory_name": loader.subcategory_name(row.category_id, row.subcategory_id),
            "department": row.department,
            "pincode_or_area": row.pincode_or_area,
            "language": row.language,
            "days_waiting": _days_waiting(row.created_at, now),
            "linked_count": row.linked_count,
            "base_priority": row.base_priority,
            "live_priority": live,
            "ai_summary_en": row.english_summary,
            "status": row.status,
            "possibly_related": row.primary_complaint_id is not None and row.link_status is None,
            "link_status": row.link_status,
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
        "category_name": loader.category_name(row.category_id),
        "subcategory_id": row.subcategory_id,
        "subcategory_name": loader.subcategory_name(row.category_id, row.subcategory_id),
        "department": row.department,
        "sla_days": row.sla_days,
        "language": row.language,
        "transcript": row.transcript,
        "collected_fields": row.collected_fields,
        "field_labels": {
            key: loader.field_label(key) for key in (row.collected_fields or {})
        },
        "english_summary": row.english_summary,
        "pincode_or_area": row.pincode_or_area,
        "status": row.status,
        "base_priority": row.base_priority,
        "live_priority": compute_live_priority(row, now=now),
        "days_waiting": _days_waiting(row.created_at, now),
        "primary_complaint_id": row.primary_complaint_id,
        "possibly_related": row.primary_complaint_id is not None and row.link_status is None,
        "link_status": row.link_status,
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


class LinkReviewResponse(BaseModel):
    complaint_id: str
    primary_complaint_id: str | None
    link_status: str | None


def _member_or_409(complaint_id: str, db: Session) -> Complaint:
    """The member complaint wearing an active (pending or confirmed) link."""
    row = db.get(Complaint, complaint_id)
    if row is None:
        raise HTTPException(status_code=404, detail="complaint not found")
    if row.primary_complaint_id is None:
        raise HTTPException(status_code=409, detail="complaint has no active link suggestion")
    return row


@router.post("/complaints/{complaint_id}/link/confirm", response_model=LinkReviewResponse)
def confirm_link(complaint_id: str, db: Session = Depends(get_db)):
    """Officer accepts the duplicate suggestion: the link stays, review badge clears."""
    row = _member_or_409(complaint_id, db)
    row.link_status = "confirmed"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"complaint_id": row.complaint_id, "primary_complaint_id": row.primary_complaint_id, "link_status": row.link_status}


@router.post("/complaints/{complaint_id}/link/reject", response_model=LinkReviewResponse)
def reject_link(complaint_id: str, db: Session = Depends(get_db)):
    """Officer disagrees: unlink from the primary (final) — the priority boost goes away."""
    row = _member_or_409(complaint_id, db)
    primary = db.get(Complaint, row.primary_complaint_id)
    if primary is not None:
        links = [cid for cid in (primary.linked_complaint_ids or []) if cid != row.complaint_id]
        primary.linked_complaint_ids = links
        primary.linked_count = len(links)
    row.primary_complaint_id = None
    row.link_status = "rejected"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"complaint_id": row.complaint_id, "primary_complaint_id": None, "link_status": "rejected"}
