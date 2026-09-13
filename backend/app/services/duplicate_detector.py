from sqlalchemy import select

from app.models import Complaint

# Section 7 start value: 0.15 cosine distance (~0.85 similarity). Tune during testing.
COSINE_DISTANCE_THRESHOLD = 0.15
TOP_K = 5


def find_primary_for(db, category_id: str, embedding, pincode_or_area: str | None) -> tuple[Complaint | None, float]:
    """Metadata-filtered ANN search (Section 7).

    Filter by category (+ location when available) BEFORE the vector search,
    then order by pgvector cosine distance. Returns (primary_candidate, distance).
    """
    if embedding is None:
        return None, 1.0
    query = db.query(Complaint).filter(
        Complaint.category_id == category_id,
        Complaint.embedding.isnot(None),
    )
    if pincode_or_area:
        query = query.filter(Complaint.pincode_or_area == pincode_or_area)
    candidate = (
        query.order_by(Complaint.embedding.cosine_distance(embedding))
        .first()
    )
    if candidate is None:
        return None, 1.0
    distance = db.execute(
        select(Complaint.embedding.cosine_distance(embedding))
        .where(Complaint.complaint_id == candidate.complaint_id)
    ).scalar()
    if distance is not None and distance < COSINE_DISTANCE_THRESHOLD:
        return candidate, distance
    return None, distance or 1.0


def link_to_primary(db, new_complaint: Complaint, match: Complaint) -> None:
    """Canonical-primary linking (Section 7).

    The new complaint points at the match's primary (or the match itself),
    and ONLY the primary's list/count grows — a 3-complaint chain must not
    double-count across every pair.
    """
    primary_id = match.primary_complaint_id or match.complaint_id
    new_complaint.primary_complaint_id = primary_id
    primary = db.get(Complaint, primary_id)
    if primary is not None:
        links = list(primary.linked_complaint_ids or [])
        if new_complaint.complaint_id not in links:
            links.append(new_complaint.complaint_id)
            primary.linked_complaint_ids = links
            primary.linked_count = len(links)
