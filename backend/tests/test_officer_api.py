import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import sessions
from app.db import engine
from app.main import app
from app.models import Complaint
from app.services import complaint_service
from app.services.priority_engine import compute_live_priority
from tests.conftest import TEST_OFFICER_PASSCODE

client = TestClient(app)
client.headers.update({"X-Officer-Passcode": TEST_OFFICER_PASSCODE})
unauth_client = TestClient(app)


@pytest.fixture(autouse=True)
def cleanup(clean_complaints_table):
    """Empty deterministic table for every test; seeded demo data restored after."""
    yield


def _file(category, language="en", summary="Generic summary text", pincode=None, age_days=0):
    s = sessions.create_session(language)
    s.stage = "CONFIRMING"
    s.category = category
    s.transcript = [{"role": "user", "content": "sample complaint text"}]
    s.collected_fields = {"location": "MG Road"} if pincode else {}

    def _summarize(session):
        return summary, pincode

    from datetime import datetime, timedelta, timezone

    result = complaint_service.file_complaint(s, summarize_fn=_summarize)
    if age_days:
        with Session(engine) as db:
            row = db.get(Complaint, result.complaint_id)
            row.created_at = datetime.now(timezone.utc) - timedelta(days=age_days)
            row.updated_at = row.created_at
            db.commit()
    return result


def test_list_sorted_by_live_priority_desc():
    a = _file("electricity", summary="Power outage, MG Road Sector 4", pincode="mg road sector 4", age_days=30)
    b = _file("electricity", summary="Power outage, MG Road Sector 4", pincode="mg road sector 4", age_days=0)
    c = _file("police", summary="Harassment report", pincode=None, age_days=1)

    resp = client.get("/officer/complaints")
    assert resp.status_code == 200
    items = resp.json()
    ids = [i["complaint_id"] for i in items]

    # electricity complaint filed first is 30 days old with a linked duplicate -> highest live score
    assert ids.index(a.complaint_id) < ids.index(c.complaint_id) < ids.index(b.complaint_id)
    priorities = [i["live_priority"] for i in items]
    assert priorities == sorted(priorities, reverse=True)

    row_a = next(i for i in items if i["complaint_id"] == a.complaint_id)
    assert row_a["category_name"] == "Electricity Supply"
    # base 6.0 + capped time decay 15.0 + duplicate boost 4.0
    assert row_a["live_priority"] == pytest.approx(25.0)
    assert row_a["days_waiting"] == 30
    assert row_a["linked_count"] == 1
    assert row_a["possibly_related"] is False


def test_department_filter():
    e = _file("electricity", summary="Power outage, MG Road", pincode="mg road sector 4", age_days=1)
    b = _file("banking", summary="Fraud on card", pincode="kothrud", age_days=1)

    resp = client.get("/officer/complaints", params={"department": "State Electricity Distribution Board"})
    items = resp.json()
    ids = [i["complaint_id"] for i in items]
    assert e.complaint_id in ids
    assert b.complaint_id not in ids


def test_detail_returns_transcript_fields_and_links():
    a = _file("electricity", summary="Power outage, MG Road Sector 4", pincode="mg road sector 4", age_days=2)
    b = _file("electricity", language="hi", summary="Power outage, MG Road Sector 4", pincode="mg road sector 4", age_days=0)

    resp = client.get(f"/officer/complaints/{a.complaint_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["transcript"][0]["content"] == "sample complaint text"
    assert data["collected_fields"]["location"] == "MG Road"
    assert data["category_name"] == "Electricity Supply"
    assert data["field_labels"]["location"] == "Location"
    assert data["english_summary"] == "Power outage, MG Road Sector 4"
    assert data["linked_complaint_ids"] == [b.complaint_id]
    assert data["primary_complaint_id"] is None
    assert data["live_priority"] > data["base_priority"]

    resp_b = client.get(f"/officer/complaints/{b.complaint_id}")
    data_b = resp_b.json()
    assert data_b["primary_complaint_id"] == a.complaint_id
    assert data_b["possibly_related"] is True

    resp_links = client.get(f"/officer/complaints/{a.complaint_id}/linked")
    links = resp_links.json()
    assert [l["complaint_id"] for l in links] == [b.complaint_id]
    assert links[0]["language"] == "hi"


def test_status_patch_forward_only():
    row = _file("municipal", summary="Garbage pile, ward 3", pincode=None, age_days=1)

    r1 = client.patch(f"/officer/complaints/{row.complaint_id}/status", json={"status": "in_progress"})
    assert r1.status_code == 200
    assert r1.json()["status"] == "in_progress"

    r2 = client.patch(f"/officer/complaints/{row.complaint_id}/status", json={"status": "resolved"})
    assert r2.status_code == 200

    r3 = client.patch(f"/officer/complaints/{row.complaint_id}/status", json={"status": "filed"})
    assert r3.status_code == 409


def test_status_patch_rejects_invalid_enum():
    row = _file("municipal", summary="Garbage pile, ward 4", pincode=None, age_days=1)
    resp = client.patch(f"/officer/complaints/{row.complaint_id}/status", json={"status": "archived"})
    assert resp.status_code == 422


def test_status_patch_unknown_id_404():
    resp = client.patch("/officer/complaints/CRG-2026-00000/status", json={"status": "resolved"})
    assert resp.status_code == 404


def test_detail_unknown_id_404():
    assert client.get("/officer/complaints/CRG-2026-00000").status_code == 404


def test_officer_routes_require_passcode():
    assert unauth_client.get("/officer/complaints").status_code == 401
    assert unauth_client.get("/officer/stats").status_code == 401
    assert unauth_client.get("/officer/departments").status_code == 401
    wrong = {"X-Officer-Passcode": "wrong-passcode"}
    assert unauth_client.get("/officer/complaints", headers=wrong).status_code == 401


def test_officer_auth_check():
    assert unauth_client.get("/officer/auth").status_code == 401
    assert (
        unauth_client.get("/officer/auth", headers={"X-Officer-Passcode": "nope"}).status_code
        == 401
    )
    resp = unauth_client.get(
        "/officer/auth", headers={"X-Officer-Passcode": TEST_OFFICER_PASSCODE}
    )
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


def test_officer_unconfigured_returns_503(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "officer_passcode", "")
    resp = unauth_client.get(
        "/officer/complaints", headers={"X-Officer-Passcode": "anything"}
    )
    assert resp.status_code == 503


def test_officer_export_requires_auth():
    assert unauth_client.get("/officer/export").status_code == 401
    resp = client.get("/officer/export")
    assert resp.status_code == 200
    assert resp.json()["format"] == "cpgrams-backup-v1"


def test_officer_export_contains_embeddings():
    row = _file("electricity", summary="Power outage", pincode=None, age_days=1)
    data = client.get("/officer/export").json()
    assert data["count"] == 1
    item = data["complaints"][0]
    assert item["complaint_id"] == row.complaint_id
    assert isinstance(item["embedding"], list)
    assert len(item["embedding"]) == 384
    assert item["created_at"]


def test_departments_endpoint():
    _file("electricity", summary="Power outage", pincode=None, age_days=1)
    _file("banking", summary="Card fraud", pincode=None, age_days=1)
    departments = client.get("/officer/departments").json()
    assert "State Electricity Distribution Board" in departments
    assert "Department of Financial Services" in departments
    assert departments == sorted(departments)


def test_stats_endpoint():
    a = _file("electricity", summary="Power outage", pincode=None, age_days=31)
    _file("banking", summary="Card fraud", pincode=None, age_days=0)
    stats = client.get("/officer/stats").json()
    assert stats["total"] == 2
    assert stats["filed"] == 2
    assert stats["in_progress"] == 0
    assert stats["resolved"] == 0
    assert stats["high_priority"] >= 1
    assert a.complaint_id
