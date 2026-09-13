import random

import pytest
from sqlalchemy import select, text

from app.config import settings
from app.db import Base, engine
from app.models import Complaint
from sqlalchemy.orm import Session

TST_PREFIX = "TST-VEC-"


@pytest.fixture()
def session():
    with Session(engine) as s:
        yield s


def _cleanup(s: Session):
    s.execute(text("DELETE FROM complaints WHERE complaint_id LIKE :p"), {"p": TST_PREFIX + "%"})
    s.commit()


@pytest.fixture(autouse=True)
def cleanup(session):
    _cleanup(session)
    yield
    _cleanup(session)


def test_table_exists():
    name = engine.connect().execute(
        text("SELECT to_regclass('public.complaints')")
    ).scalar()
    assert name == "complaints"


def test_pgvector_extension_enabled():
    ver = engine.connect().execute(
        text("SELECT extversion FROM pg_extension WHERE extname='vector'")
    ).scalar()
    assert ver is not None


def _make_complaint(cid: str, vec: list[float] | None, category="electricity", area="mg road sector 4"):
    return Complaint(
        complaint_id=cid,
        category_id=category,
        subcategory_id="power_outage",
        department="State Electricity Distribution Board",
        sla_days=5,
        language="en",
        transcript=[{"role": "user", "content": "test"}],
        raw_text="power outage since morning",
        collected_fields={"location": "MG Road Sector 4", "duration": "since morning"},
        english_summary="Streetlight outage, MG Road Sector 4",
        pincode_or_area=area,
        base_priority=6.0,
        embedding=vec,
    )


def test_insert_with_embedding_and_defaults(session: Session):
    vec = [round(random.uniform(-0.05, 0.05), 6) for _ in range(384)]
    c = _make_complaint(TST_PREFIX + "A", vec)
    session.add(c)
    session.commit()

    row = session.get(Complaint, TST_PREFIX + "A")
    assert row is not None
    assert row.status == "filed"
    assert row.linked_complaint_ids == []
    assert row.linked_count == 0
    assert row.primary_complaint_id is None
    assert row.created_at is not None and row.updated_at is not None
    stored = row.embedding.to_list() if hasattr(row.embedding, "to_list") else list(row.embedding)
    assert len(stored) == 384
    assert stored == pytest.approx(vec, abs=1e-5)


def test_cosine_distance_roundtrip(session: Session):
    base = [round(random.uniform(-0.05, 0.05), 6) for _ in range(384)]
    different = [round(random.uniform(-0.05, 0.05), 6) for _ in range(384)]
    session.add(_make_complaint(TST_PREFIX + "A", base))
    session.add(_make_complaint(TST_PREFIX + "B", different))
    session.commit()

    # identical vector -> distance ~ 0
    near = (
        session.query(Complaint)
        .filter(Complaint.complaint_id == TST_PREFIX + "A")
        .order_by(Complaint.embedding.cosine_distance(base))
        .first()
    )
    assert near.complaint_id == TST_PREFIX + "A"

    dist_identical = session.execute(
        select(Complaint.embedding.cosine_distance(base))
        .where(Complaint.complaint_id == TST_PREFIX + "A")
    ).scalar()
    assert dist_identical == pytest.approx(0.0, abs=1e-5)

    # different vector ranks further away
    dist_other = session.execute(
        select(Complaint.embedding.cosine_distance(different))
        .where(Complaint.complaint_id == TST_PREFIX + "A")
    ).scalar()
    assert dist_other > 0.001


def test_metadata_filtered_vector_search(session: Session):
    base = [round(random.uniform(-0.05, 0.05), 6) for _ in range(384)]
    session.add(_make_complaint(TST_PREFIX + "A", base, category="electricity", area="mg road sector 4"))
    session.add(_make_complaint(TST_PREFIX + "C", base, category="police", area="mg road sector 4"))
    session.commit()

    results = (
        session.query(Complaint)
        .filter(Complaint.complaint_id.like(TST_PREFIX + "%"))
        .filter(Complaint.category_id == "electricity")
        .filter(Complaint.pincode_or_area == "mg road sector 4")
        .order_by(Complaint.embedding.cosine_distance(base))
        .limit(5)
        .all()
    )
    assert len(results) == 1
    assert results[0].complaint_id == TST_PREFIX + "A"


def test_status_update_valid_values(session: Session):
    session.add(_make_complaint(TST_PREFIX + "A", None))
    session.commit()
    row = session.get(Complaint, TST_PREFIX + "A")
    row.status = "in_progress"
    session.commit()
    assert session.get(Complaint, TST_PREFIX + "A").status == "in_progress"
    row.status = "resolved"
    session.commit()
    assert session.get(Complaint, TST_PREFIX + "A").status == "resolved"


def test_downgrade_upgrade_clean():
    from alembic.config import Config
    from alembic import command
    from sqlalchemy.orm import Session as SASession

    # Snapshot all rows (incl. seeded demo data) so the round-trip is non-destructive
    with SASession(engine) as s:
        snapshot = [
            {c.name: getattr(r, c.name) for c in Complaint.__table__.columns}
            for r in s.query(Complaint).all()
        ]

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "base")
    name = engine.connect().execute(
        text("SELECT to_regclass('public.complaints')")
    ).scalar()
    assert name is None
    command.upgrade(cfg, "head")
    name = engine.connect().execute(
        text("SELECT to_regclass('public.complaints')")
    ).scalar()
    assert name == "complaints"

    with SASession(engine) as s:
        for d in snapshot:
            s.add(Complaint(**d))
        s.commit()
        assert s.query(Complaint).count() == len(snapshot)
