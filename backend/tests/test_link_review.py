import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agent import sessions
from app.db import engine
from app.main import app
from app.services import complaint_service
from app.services.priority_engine import compute_live_priority
from tests.conftest import TEST_OFFICER_PASSCODE

client = TestClient(app)
client.headers.update({"X-Officer-Passcode": TEST_OFFICER_PASSCODE})


@pytest.fixture(autouse=True)
def cleanup(clean_complaints_table):
    yield


def _file(category, summary, pincode):
    s = sessions.create_session("en")
    s.stage = "CONFIRMING"
    s.category = category
    s.transcript = [{"role": "user", "content": "sample text"}]
    s.collected_fields = {"location": "x"} if pincode else {}
    return complaint_service.file_complaint(
        s, summarize_fn=lambda session: (summary, pincode)
    )


def _linked_pair():
    a = _file("municipal", "Dead bird found near pond, Sector 24, Peepal Wali Gali", "sector 24 peepal wali gali")
    b = _file("municipal", "Dead bird found, Peepal Wali Gali", "peepal wali gali")
    return a, b


def test_confirm_sets_link_status_and_clears_review_badge():
    a, b = _linked_pair()
    with Session(engine) as s:
        assert s.get(complaint_service.Complaint, b.complaint_id).link_status is None  # pending

    resp = client.post(f"/officer/complaints/{b.complaint_id}/link/confirm")
    assert resp.status_code == 200
    assert resp.json()["link_status"] == "confirmed"

    detail = client.get(f"/officer/complaints/{b.complaint_id}").json()
    assert detail["link_status"] == "confirmed"
    assert detail["possibly_related"] is False  # no longer pending review
    assert detail["primary_complaint_id"] == a.complaint_id  # link kept


def test_reject_clears_link_and_priority_boost():
    a, b = _linked_pair()

    with Session(engine) as s:
        primary_before = s.get(complaint_service.Complaint, a.complaint_id)
        boost_before = compute_live_priority(primary_before) - primary_before.base_priority
        assert boost_before == pytest.approx(4.0)  # duplicate boost from 1 linked member

    resp = client.post(f"/officer/complaints/{b.complaint_id}/link/reject")
    assert resp.status_code == 200
    assert resp.json() == {
        "complaint_id": b.complaint_id,
        "primary_complaint_id": None,
        "link_status": "rejected",
    }

    with Session(engine) as s:
        primary = s.get(complaint_service.Complaint, a.complaint_id)
        member = s.get(complaint_service.Complaint, b.complaint_id)
        assert member.primary_complaint_id is None  # rejection is final
        assert member.link_status == "rejected"
        assert member.linked_count == 0
        assert primary.linked_complaint_ids == []
        assert primary.linked_count == 0
        boost_after = compute_live_priority(primary) - primary.base_priority
        assert boost_after == 0.0  # boost removed immediately

    detail = client.get(f"/officer/complaints/{b.complaint_id}").json()
    assert detail["possibly_related"] is False


def test_reject_is_final_confirm_then_409():
    a, b = _linked_pair()
    assert client.post(f"/officer/complaints/{b.complaint_id}/link/reject").status_code == 200
    # rejection cleared the link; confirming again has nothing to act on
    resp = client.post(f"/officer/complaints/{b.complaint_id}/link/confirm")
    assert resp.status_code == 409
    resp2 = client.post(f"/officer/complaints/{b.complaint_id}/link/reject")
    assert resp2.status_code == 409


def test_actions_on_unlinked_complaint_409():
    solo = _file("police", "Harassment report", None)
    for action in ("confirm", "reject"):
        resp = client.post(f"/officer/complaints/{solo.complaint_id}/link/{action}")
        assert resp.status_code == 409


def test_unknown_complaint_404():
    assert client.post("/officer/complaints/CRG-2026-00000/link/confirm").status_code == 404
    assert client.post("/officer/complaints/CRG-2026-00000/link/reject").status_code == 404


def test_list_exposes_link_status():
    a, b = _linked_pair()
    items = client.get("/officer/complaints").json()
    by_id = {i["complaint_id"]: i for i in items}
    assert by_id[b.complaint_id]["possibly_related"] is True
    assert by_id[b.complaint_id]["link_status"] is None

    client.post(f"/officer/complaints/{b.complaint_id}/link/confirm")
    items = client.get("/officer/complaints").json()
    by_id = {i["complaint_id"]: i for i in items}
    assert by_id[b.complaint_id]["link_status"] == "confirmed"
    assert by_id[b.complaint_id]["possibly_related"] is False


def test_confirm_then_reject_roundtrip():
    a, b = _linked_pair()
    assert client.post(f"/officer/complaints/{b.complaint_id}/link/confirm").status_code == 200
    resp = client.post(f"/officer/complaints/{b.complaint_id}/link/reject")
    assert resp.status_code == 200
    with Session(engine) as s:
        assert s.get(complaint_service.Complaint, b.complaint_id).link_status == "rejected"
        assert s.get(complaint_service.Complaint, a.complaint_id).linked_count == 0
