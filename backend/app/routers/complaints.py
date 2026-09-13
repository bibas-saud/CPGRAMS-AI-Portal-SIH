from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Complaint

router = APIRouter()


class ComplaintStatusResponse(BaseModel):
    complaint_id: str
    category_id: str
    subcategory_id: str | None
    department: str
    sla_days: int
    status: str
    created_at: str


@router.get("/complaints/{complaint_id}", response_model=ComplaintStatusResponse)
def get_complaint_status(complaint_id: str, db: Session = Depends(get_db)):
    row = db.get(Complaint, complaint_id)
    if row is None:
        raise HTTPException(status_code=404, detail="complaint not found")
    return {
        "complaint_id": row.complaint_id,
        "category_id": row.category_id,
        "subcategory_id": row.subcategory_id,
        "department": row.department,
        "sla_days": row.sla_days,
        "status": row.status,
        "created_at": row.created_at.isoformat(),
    }
