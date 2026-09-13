from datetime import datetime, timezone

from app.knowledge import loader


def compute_base_priority(complaint, rules: dict | None = None) -> float:
    """Base + severity, frozen at filing time (Section 8).

    Severity scans BOTH keyword lists against raw_text + english_summary —
    Hinglish complaints must still score keywords from either language.
    """
    rules = rules or loader.priority_rules()
    base = float(rules["base_weight"][complaint.category_id])
    text = (complaint.raw_text + " " + complaint.english_summary).lower()
    severity = sum(
        weight
        for keyword_set in (rules["severity_keywords_en"], rules["severity_keywords_hi"])
        for kw, weight in keyword_set.items()
        if kw in text
    )
    return base + severity


def compute_live_priority(complaint, rules: dict | None = None, now: datetime | None = None) -> float:
    """Query-time priority: base (stored) + time decay + duplicate boost (Section 8).

    Never persisted; the dashboard recomputes on read.
    """
    rules = rules or loader.priority_rules()
    now = now or datetime.now(timezone.utc)
    created = complaint.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    days_waiting = (now - created).days

    decay = rules["time_decay"]
    time_points = min(
        max(days_waiting, 0) * decay["points_per_day_waiting"],
        decay["max_time_points"],
    )
    boost = rules["duplicate_boost"]
    dup_points = min(
        complaint.linked_count * boost["points_per_linked_complaint"],
        boost["max_duplicate_points"],
    )
    return complaint.base_priority + time_points + dup_points
