import random
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from app.agent.schemas import SessionState
from app.db import SessionLocal
from app.knowledge import loader
from app.models import Complaint
from app.services import duplicate_detector
from app.services.priority_engine import compute_base_priority
from app.services.summarizer import summarize


@dataclass
class ComplaintResult:
    complaint_id: str
    department: str
    sla_days: int
    linked: bool = False


def generate_complaint_id(existing_checker=None) -> str:
    """CRG-YYYY-XXXXX, generated in application code; regenerated on collision (Section 12)."""
    while True:
        cid = f"CRG-{datetime.now().year}-{random.randint(0, 99999):05d}"
        if existing_checker is None or not existing_checker(cid):
            return cid


def _raw_text(session: SessionState) -> str:
    return " ".join(
        m["content"] for m in session.transcript
        if m["role"] == "user" and m["content"]
    ).strip()


def file_complaint(session: SessionState, summarize_fn=None, embed_fn=None) -> ComplaintResult:
    """Full filing pipeline (Sections 7, 8, 12).

    1. English-normalized summary + pincode_or_area (one LLM call).
    2. Embed the summary locally (all-MiniLM-L6-v2).
    3. Metadata-filtered duplicate search; canonical-primary linking if close.
    4. base_priority = category weight + severity, frozen on the row.
    """
    dept = loader.get_department(session.category)
    summarize_call = summarize_fn or summarize
    english_summary, pincode_or_area = summarize_call(session)

    embedding = None
    embed_call = embed_fn
    if embed_call is None:
        from app.services.embeddings import embed_text

        embed_call = embed_text

    with SessionLocal() as db:
        def exists(cid: str) -> bool:
            return db.execute(
                select(Complaint.complaint_id).where(Complaint.complaint_id == cid)
            ).scalar() is not None

        complaint = Complaint(
            complaint_id=generate_complaint_id(exists),
            category_id=session.category,
            subcategory_id=session.subcategory,
            department=dept["department"],
            sla_days=dept["sla_days"],
            language=session.language,
            transcript=session.transcript,
            raw_text=_raw_text(session),
            collected_fields=session.collected_fields,
            english_summary=english_summary,
            pincode_or_area=pincode_or_area,
            status="filed",
        )

        try:
            embedding = embed_call(english_summary)
        except Exception:
            embedding = None  # file without embedding; skip dedup rather than fail
        complaint.embedding = embedding

        linked = False
        if embedding is not None:
            match, _distance = duplicate_detector.find_primary_for(
                db, session.category, embedding, pincode_or_area
            )
            if match is not None and match.complaint_id != complaint.complaint_id:
                duplicate_detector.link_to_primary(db, complaint, match)
                linked = True

        complaint.base_priority = compute_base_priority(complaint)
        db.add(complaint)
        db.commit()

        return ComplaintResult(
            complaint_id=complaint.complaint_id,
            department=dept["department"],
            sla_days=dept["sla_days"],
            linked=linked,
        )
