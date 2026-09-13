from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.priority_engine import compute_base_priority, compute_live_priority


def _complaint(category="police", raw="", summary="", linked=0, days_old=0, base=0.0):
    return SimpleNamespace(
        category_id=category,
        raw_text=raw,
        english_summary=summary,
        linked_count=linked,
        base_priority=base,
        created_at=datetime.now(timezone.utc) - timedelta(days=days_old),
    )


def test_base_severity_english_keywords():
    c = _complaint(category="police", raw="this is life-threatening", summary="report fraud")
    assert compute_base_priority(c) == 9 + 10 + 7  # police 9, life-threatening 10, fraud 7


def test_base_scans_both_keyword_lists_hinglish():
    # Hindi keyword in raw_text + English keyword in summary -> both must count
    c = _complaint(category="banking", raw="मेरे साथ धोखाधड़ी हुई", summary="fraud in my account")
    assert compute_base_priority(c) == 5 + 7 + 7


def test_base_no_keywords():
    c = _complaint(category="income_tax", raw="refund pending for months", summary="tax refund delay")
    assert compute_base_priority(c) == 3


def test_base_case_insensitive_english():
    c = _complaint(category="municipal", raw="SAFETY hazard near school", summary="dangerous road")
    assert compute_base_priority(c) == 5 + 8  # safety keyword matched despite uppercase


def test_live_time_decay_three_days():
    c = _complaint(base=5.0, days_old=3)
    assert compute_live_priority(c) == 5.0 + 3 * 0.5


def test_live_time_decay_caps_at_max():
    c = _complaint(base=4.0, days_old=60)
    assert compute_live_priority(c) == 4.0 + 15.0


def test_live_duplicate_boost_and_cap():
    c = _complaint(base=5.0, linked=3)
    assert compute_live_priority(c) == 5.0 + 12.0
    c2 = _complaint(base=5.0, linked=7)
    assert compute_live_priority(c2) == 5.0 + 20.0  # min(28, 20)


def test_live_combined_everything():
    c = _complaint(
        category="police", raw="no response received", summary="",
        linked=2, days_old=3, base=15.0,  # base already includes severity: police 9 + 3
    )
    # stored base 15 + time 1.5 + dup 8 — severity is NOT re-added at read time
    assert compute_live_priority(c) == 15.0 + 1.5 + 8.0


def test_live_zero_days_no_points():
    c = _complaint(base=6.0, days_old=0, linked=0)
    assert compute_live_priority(c) == 6.0


def test_naive_created_at_treated_as_utc():
    c = _complaint(base=4.0, days_old=0)
    c.created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2)
    assert compute_live_priority(c) == 4.0 + 1.0
