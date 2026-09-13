import pytest
from sqlalchemy import select
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.agent import sessions
from app.db import engine
from app.models import Complaint
from app.services import complaint_service
from app.services.complaint_service import ComplaintResult, file_complaint

TST_PREFIX = "TST-FILING-"


@pytest.fixture(autouse=True)
def cleanup(clean_complaints_table):
    """Empty deterministic table for every test; seeded demo data restored after."""
    yield


def _session(category: str, language="en", utterances=None, collected=None):
    s = sessions.create_session(language)
    s.stage = "CONFIRMING"
    s.category = category
    s.subcategory = None
    s.transcript = [
        {"role": "user", "content": u} for u in (utterances or ["power is out since yesterday near my home"])
    ]
    s.collected_fields = collected or {}
    return s


def _fake_summary(summary: str, pincode: str | None):
    def _summarize(session):
        return summary, pincode
    return _summarize


def test_filing_writes_full_row():
    session = _session(
        "electricity",
        utterances=["No power since yesterday in MG Road Sector 4"],
        collected={"location": "MG Road Sector 4", "duration": "since yesterday"},
    )
    result = file_complaint(
        session,
        summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"),
    )

    assert result.complaint_id.startswith("CRG-2026-")
    assert result.department == "State Electricity Distribution Board"
    assert result.sla_days == 5

    with Session(engine) as s:
        row = s.get(complaint_service.Complaint, result.complaint_id)
        assert row.category_id == "electricity"
        assert row.language == "en"
        assert row.status == "filed"
        assert row.english_summary == "Power outage, MG Road Sector 4"
        assert row.pincode_or_area == "mg road sector 4"
        assert row.raw_text == "No power since yesterday in MG Road Sector 4"
        assert row.transcript[0]["content"].startswith("No power")
        assert row.collected_fields["duration"] == "since yesterday"
        assert row.base_priority == 6.0  # electricity base, no severity keywords
        assert row.primary_complaint_id is None
        assert row.linked_count == 0
        assert row.linked_complaint_ids == []
        stored = list(row.embedding)
        assert len(stored) == 384


def test_hindi_and_english_same_issue_link_to_same_primary():
    session_a = _session("electricity", language="en", utterances=["No electricity since morning"])
    a = file_complaint(session_a, summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"))

    session_b = _session("electricity", language="hi", utterances=["बिजली गुल है"])
    b = file_complaint(session_b, summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"))

    assert b.linked is True
    assert b.complaint_id != a.complaint_id
    with Session(engine) as s:
        row_a = s.get(complaint_service.Complaint, a.complaint_id)
        row_b = s.get(complaint_service.Complaint, b.complaint_id)
        # B links to A (canonical primary), never the other way around
        assert row_b.primary_complaint_id == a.complaint_id
        assert row_a.primary_complaint_id is None
        assert row_a.linked_count == 1
        assert row_a.linked_complaint_ids == [b.complaint_id]
        assert row_b.linked_count == 0
        # a Hindi-language complaint is still filed as its own record
        assert row_b.language == "hi"


def test_third_complaint_joins_same_primary_no_double_count():
    a = file_complaint(_session("electricity"), summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"))
    b = file_complaint(_session("electricity"), summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"))
    c = file_complaint(_session("electricity"), summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"))

    with Session(engine) as s:
        row_a = s.get(complaint_service.Complaint, a.complaint_id)
        row_b = s.get(complaint_service.Complaint, b.complaint_id)
        row_c = s.get(complaint_service.Complaint, c.complaint_id)
        assert row_b.primary_complaint_id == a.complaint_id
        # C must link to A (canonical), NOT to B — prevents pair-wise double counting
        assert row_c.primary_complaint_id == a.complaint_id
        assert row_a.linked_count == 2
        assert row_a.linked_complaint_ids == [b.complaint_id, c.complaint_id]
        assert row_b.linked_count == 0
        assert row_c.linked_count == 0


def test_different_category_or_location_never_links():
    a = file_complaint(_session("electricity"), summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"))
    b = file_complaint(_session("banking"), summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"))
    c = file_complaint(_session("electricity"), summarize_fn=_fake_summary("Power outage, Malviya Nagar", "malviya nagar"))

    assert b.linked is False and c.linked is False
    with Session(engine) as s:
        row_b = s.get(complaint_service.Complaint, b.complaint_id)
        row_c = s.get(complaint_service.Complaint, c.complaint_id)
        assert row_b.primary_complaint_id is None
        assert row_c.primary_complaint_id is None


def test_related_complaint_tagged_for_review_via_primary_link():
    """Section 7: linked complaints are 'possibly related — review', not merged."""
    a = file_complaint(_session("electricity"), summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"))
    b = file_complaint(_session("electricity"), summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"))
    with Session(engine) as s:
        # both rows exist independently — nothing merged
        assert s.get(complaint_service.Complaint, a.complaint_id) is not None
        assert s.get(complaint_service.Complaint, b.complaint_id) is not None
        # derivable review flag: b has a primary link
        assert b.linked is True


def test_id_generator_avoids_collision():
    taken = {"CRG-2026-00001"}

    def checker(cid: str) -> bool:
        return cid in taken

    cid = complaint_service.generate_complaint_id(checker)
    assert cid != "CRG-2026-00001"
    assert cid.startswith("CRG-2026-")


def test_stage2_fallback_links_similar_summaries_with_differing_areas():
    """The measured real-world miss: identical issue, area strings differ by one
    token set ('sector 24 ...' vs '...'), summaries near-identical but embedding
    distance ~0.58 — stage 1 exact-area filter fails, stage 2 must catch it."""
    a = file_complaint(
        _session("municipal", utterances=["Dead bird found near the pond"]),
        summarize_fn=_fake_summary(
            "Dead bird found near pond, Sector 24, Peepal Wali Gali, Ankheer",
            "sector 24 peepal wali gali ankheer",
        ),
    )
    b = file_complaint(
        _session("municipal", utterances=["Dead bird found in our lane"]),
        summarize_fn=_fake_summary(
            "Dead bird found, Peepal Wali Gali, Ankheer",
            "peepal wali gali ankheer",
        ),
    )

    assert b.linked is True
    with Session(engine) as s:
        row_a = s.get(complaint_service.Complaint, a.complaint_id)
        row_b = s.get(complaint_service.Complaint, b.complaint_id)
        assert row_b.primary_complaint_id == a.complaint_id
        assert row_a.linked_count == 1
        assert row_b.primary_complaint_id == a.complaint_id


def test_stage2_never_links_disjoint_areas():
    a = file_complaint(
        _session("municipal", utterances=["dead bird"]),
        summarize_fn=_fake_summary("Dead bird found near pond, Sector 24, Peepal Wali Gali", "sector 24 peepal wali gali"),
    )
    b = file_complaint(
        _session("municipal", utterances=["water tanker missing"]),
        summarize_fn=_fake_summary("Water tanker not delivered this week", "hinjewadi phase 2"),
    )
    assert b.linked is False
    with Session(engine) as s:
        row_b = s.get(complaint_service.Complaint, b.complaint_id)
        assert row_b.primary_complaint_id is None


def test_stage1_exact_area_still_preferred():
    """Stage 1 (exact area + 0.15) remains the primary path."""
    a = file_complaint(
        _session("electricity", utterances=["no power"]),
        summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"),
    )
    b = file_complaint(
        _session("electricity", utterances=["no power again"]),
        summarize_fn=_fake_summary("Power outage, MG Road Sector 4", "mg road sector 4"),
    )
    assert b.linked is True
    with Session(engine) as s:
        row_b = s.get(complaint_service.Complaint, b.complaint_id)
        assert row_b.primary_complaint_id == a.complaint_id


def test_summarizer_fallback_when_llm_fails():
    """If the LLM returns no tool call, the real summarizer still produces a
    deterministic fallback summary so filing never blocks (Section 7)."""
    from app.services.summarizer import summarize

    from tests.conftest import FakeLLM

    session = _session("police", utterances=["chain snatching near park"])
    session.collected_fields = {"location": "City park area"}
    fake = FakeLLM([{"content": None, "tool_calls": None}])
    summary, pincode = summarize(session, llm=fake)

    assert summary == "police; City park area"
    assert pincode is None
