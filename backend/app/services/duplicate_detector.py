import re

from sqlalchemy import select

from app.models import Complaint

# Stage 1 (Section 7 start value): metadata filter + cosine distance threshold.
COSINE_DISTANCE_THRESHOLD = 0.15

# Stage 2 fallback: short, place-name-heavy summaries vary a lot in embedding
# space (measured: two near-identical dead-bird reports sat at 0.577), so a
# no-candidate stage-1 result falls back to a category-only ANN pass with a
# looser threshold gated by area token overlap. Linked complaints are still
# only tagged "possibly related — review", never merged (Section 7).
FALLBACK_DISTANCE_THRESHOLD = 0.6
FALLBACK_AREA_JACCARD = 0.6
STRICT_NULL_AREA_THRESHOLD = 0.1
TOP_K = 5

_PUNCT = re.compile(r"[^a-z0-9\s]+")


def normalize_area(area: str | None) -> str | None:
    """Deterministic locality normalization: lowercase, punctuation stripped,
    whitespace collapsed ('Sector 24, Peepal Wali Gali!' -> 'sector 24 peepal wali gali')."""
    if not area:
        return None
    cleaned = _PUNCT.sub(" ", area.lower())
    cleaned = " ".join(cleaned.split())
    return cleaned or None


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def areas_compatible(new_area: str | None, other_area: str | None) -> bool:
    """Token-overlap gate for the fallback stage: the two locality strings must
    plausibly describe the same place even when they are not byte-equal."""
    a = normalize_area(new_area)
    b = normalize_area(other_area)
    if a is None or b is None:
        return a == b
    return _jaccard(set(a.split()), set(b.split())) >= FALLBACK_AREA_JACCARD


def _distance(db, complaint_id: str, embedding) -> float | None:
    return db.execute(
        select(Complaint.embedding.cosine_distance(embedding))
        .where(Complaint.complaint_id == complaint_id)
    ).scalar()


def find_primary_for(
    db,
    category_id: str,
    embedding,
    pincode_or_area: str | None,
    exclude_id: str | None = None,
) -> tuple[Complaint | None, float]:
    """Metadata-filtered ANN search with a two-stage fallback (Section 7, tuned).

    Stage 1: filter by category (+ exact area when available) BEFORE the vector
    search; accept the top match under the spec's 0.15 cosine distance.
    Stage 2 (only when stage 1 yields no accepted candidate): category-only
    top-K pass with a looser threshold, gated by area token overlap.
    Returns (primary_candidate, distance) or (None, best_distance_seen).
    """
    if embedding is None:
        return None, 1.0

    query = db.query(Complaint).filter(
        Complaint.category_id == category_id,
        Complaint.embedding.isnot(None),
    )
    if exclude_id:
        query = query.filter(Complaint.complaint_id != exclude_id)
    if pincode_or_area:
        query = query.filter(Complaint.pincode_or_area == pincode_or_area)
    candidate = query.order_by(Complaint.embedding.cosine_distance(embedding)).first()

    best_distance = 1.0
    if candidate is not None:
        distance = _distance(db, candidate.complaint_id, embedding)
        best_distance = distance or 1.0
        if distance is not None and distance < COSINE_DISTANCE_THRESHOLD:
            return candidate, distance

    # Stage 2: category-only, top-K, looser threshold + area compatibility gate.
    base = db.query(Complaint).filter(
        Complaint.category_id == category_id,
        Complaint.embedding.isnot(None),
    )
    if exclude_id:
        base = base.filter(Complaint.complaint_id != exclude_id)
    ranked = base.order_by(Complaint.embedding.cosine_distance(embedding)).limit(TOP_K).all()
    for row in ranked:
        distance = _distance(db, row.complaint_id, embedding)
        if distance is None:
            continue
        best_distance = min(best_distance, distance)
        if normalize_area(pincode_or_area) is None or normalize_area(row.pincode_or_area) is None:
            # One side has no area at all: keep this case stricter than the spec's
            # 0.15 to avoid cross-neighbourhood links on weak evidence.
            if distance < STRICT_NULL_AREA_THRESHOLD:
                return row, distance
        elif distance < FALLBACK_DISTANCE_THRESHOLD and areas_compatible(
            pincode_or_area, row.pincode_or_area
        ):
            return row, distance
    return None, best_distance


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
