import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import engine
from app.models import Complaint
from app.scripts.seed_demo import seed


@pytest.fixture(autouse=True)
def cleanup(clean_complaints_table):
    """Empty deterministic table for every test; seeded demo data restored after."""
    yield


def test_seed_creates_clusters_and_variety():
    import uuid as uuid_mod

    def make_id(db):
        return f"CRG-2026-{uuid_mod.uuid4().hex[:5].upper()}"

    ids = seed(reset=False, make_id=make_id)
    assert len(ids) == 15

    with Session(engine) as s:
        rows = s.query(Complaint).filter(Complaint.complaint_id.in_(ids)).all()
        assert len(rows) == 15
        categories = {r.category_id for r in rows}
        assert len(categories) >= 8  # broad category spread
        statuses = {r.status for r in rows}
        assert statuses <= {"filed", "in_progress", "resolved"}
        assert "resolved" in statuses and "in_progress" in statuses

        # electricity outage cluster: one primary with 2 linked
        elec = [r for r in rows if r.category_id == "electricity" and r.pincode_or_area == "mg road sector 4"]
        primaries = [r for r in elec if r.primary_complaint_id is None]
        linked = [r for r in elec if r.primary_complaint_id is not None]
        assert len(primaries) == 1 and len(linked) == 2
        assert primaries[0].linked_count == 2
        assert set(primaries[0].linked_complaint_ids) == {r.complaint_id for r in linked}

        # banking fraud cluster: one primary with 1 linked
        bank = [r for r in rows if r.category_id == "banking"]
        bank_primaries = [r for r in bank if r.primary_complaint_id is None]
        bank_linked = [r for r in bank if r.primary_complaint_id is not None]
        assert len(bank_primaries) == 1 and len(bank_linked) == 1

        # every row has an embedding so the dashboard is fully functional
        assert all(r.embedding is not None for r in rows)
        assert all(r.base_priority > 0 for r in rows)
