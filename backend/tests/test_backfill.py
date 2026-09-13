import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import sessions
from app.db import engine
from app.models import Complaint
from app.scripts.backfill_duplicates import backfill
from app.services import complaint_service


@pytest.fixture(autouse=True)
def cleanup(clean_complaints_table):
    yield


def _file(category, summary, pincode, language="en"):
    s = sessions.create_session(language)
    s.stage = "CONFIRMING"
    s.category = category
    s.transcript = [{"role": "user", "content": "sample text"}]
    s.collected_fields = {"location": "x"} if pincode else {}
    return complaint_service.file_complaint(
        s, summarize_fn=lambda session: (summary, pincode)
    )


def _no_self_links():
    with Session(engine) as s:
        for r in s.query(Complaint).all():
            assert r.primary_complaint_id != r.complaint_id, f"{r.complaint_id} self-linked"
            assert r.complaint_id not in (r.linked_complaint_ids or []), (
                f"{r.complaint_id} contains itself in links"
            )


def _unlink_simulate_prefix(db, complaint_id: str):
    """Reset a row to the pre-fix state (no primary, no links) so backfill has
    something to find — mimicking complaints filed before the two-stage fix."""
    r = db.get(Complaint, complaint_id)
    r.primary_complaint_id = None
    r.linked_complaint_ids = []
    r.linked_count = 0
    db.commit()


def test_backfill_links_unlinked_pair_and_never_self_links():
    a = _file("municipal", "Dead bird found near pond, Sector 24, Peepal Wali Gali", "sector 24 peepal wali gali")
    b = _file("municipal", "Dead bird found, Peepal Wali Gali", "peepal wali gali")

    # filing already links b -> a; simulate the historical miss instead
    with Session(engine) as s:
        _unlink_simulate_prefix(s, b.complaint_id)
        s.get(Complaint, a.complaint_id).linked_count = 0
        s.get(Complaint, a.complaint_id).linked_complaint_ids = []
        s.commit()

    links = backfill(apply=True)
    _no_self_links()
    pair = {(n, p) for n, p, _ in links}
    assert (b.complaint_id, a.complaint_id) in pair or (a.complaint_id, b.complaint_id) in pair

    with Session(engine) as s:
        row_a = s.get(Complaint, a.complaint_id)
        row_b = s.get(Complaint, b.complaint_id)
        # exactly one canonical primary; the other points at it
        assert (row_a.primary_complaint_id is None) != (row_b.primary_complaint_id is None)
        primary = row_a if row_a.primary_complaint_id is None else row_b
        member = row_b if primary is row_a else row_a
        assert member.primary_complaint_id == primary.complaint_id
        assert primary.linked_count == 1
        assert primary.linked_complaint_ids == [member.complaint_id]


def test_backfill_is_idempotent():
    a = _file("municipal", "Dead bird found near pond, Sector 24, Peepal Wali Gali", "sector 24 peepal wali gali")
    b = _file("municipal", "Dead bird found, Peepal Wali Gali", "peepal wali gali")
    with Session(engine) as s:
        _unlink_simulate_prefix(s, b.complaint_id)
        s.get(Complaint, a.complaint_id).linked_count = 0
        s.get(Complaint, a.complaint_id).linked_complaint_ids = []
        s.commit()
    backfill(apply=True)

    second = backfill(apply=True)
    assert second == []
    _no_self_links()


def test_backfill_does_not_relink_primaries():
    """A row that already is a primary (linked_count > 0) must never be
    re-processed — that's the self-link bug the first backfill version had."""
    a = _file("electricity", "Power outage, MG Road Sector 4", "mg road sector 4")
    _file("electricity", "Power outage, MG Road Sector 4", "mg road sector 4")
    backfill(apply=True)
    _no_self_links()

    third = backfill(apply=True)
    assert third == []
    with Session(engine) as s:
        row_a = s.get(Complaint, a.complaint_id)
        assert row_a.primary_complaint_id is None  # stays a primary
        assert row_a.complaint_id not in (row_a.linked_complaint_ids or [])
