import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.main import app
from app.services import complaint_service

client = TestClient(app)
TST_PREFIX = "TST-CR-"


@pytest.fixture()
def filed_complaint():
    from app.agent import sessions

    s = sessions.create_session("en")
    s.stage = "CONFIRMING"
    s.category = "municipal"
    s.transcript = [{"role": "user", "content": "pothole on MG Road"}]
    s.collected_fields = {"location": "MG Road"}

    def _summarize(session):
        return "Pothole damage, MG Road", "mg road"

    result = complaint_service.file_complaint(
        s,
        summarize_fn=_summarize,
    )
    yield result
    with Session(engine) as db:
        db.execute(text("DELETE FROM complaints WHERE complaint_id LIKE :p"), {"p": TST_PREFIX + "%"})
        db.commit()


def test_get_complaint_status(filed_complaint):
    resp = client.get(f"/complaints/{filed_complaint.complaint_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["complaint_id"] == filed_complaint.complaint_id
    assert data["category_id"] == "municipal"
    assert data["department"] == "Urban Local Body / Municipal Corporation"
    assert data["sla_days"] == 10
    assert data["status"] == "filed"
    assert data["created_at"]
    assert data["category_name"] == "Municipal Services"
    assert data["status_label"] == "Filed"
    assert data["expected_resolution_date"]
    assert data["days_waiting"] == 0
    assert len(data["timeline"]) == 3
    assert data["timeline"][0]["current"] is True
    assert data["timeline"][0]["complete"] is True


def test_get_unknown_complaint_404():
    assert client.get("/complaints/CRG-2026-00000").status_code == 404
