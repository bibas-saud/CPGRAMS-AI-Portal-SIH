import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import engine
from app.models import Complaint
from app.services.priority_engine import compute_live_priority

pytestmark = pytest.mark.skipif(
    not settings.groq_api_key, reason="GROQ_API_KEY not set"
)

from app.agent.orchestrator import ConversationOrchestrator  # noqa: E402

from tests.conftest import fresh_session  # noqa: E402


@pytest.fixture(autouse=True)
def _cleanup_filed():
    filed_ids: list[str] = []
    yield filed_ids
    for cid in filed_ids:
        with Session(engine) as s:
            s.execute(text("DELETE FROM complaints WHERE complaint_id = :cid"), {"cid": cid})
            s.commit()


def test_live_hindi_filing_full_pipeline(_cleanup_filed):
    """Real pipeline: Hindi chat -> confirm -> Supabase row with English summary."""
    filed_ids = _cleanup_filed
    session = fresh_session("hi")
    orch = ConversationOrchestrator()

    r1 = orch.handle_message(
        session,
        "मेरे इलाके में कल रात से बिजली गुल है, मैं एमजी रोड सेक्टर 4 पुणे में रहता हूँ",
    )
    assert session.stage in ("GATHERING_FIELDS", "CONFIRMING")

    r2 = orch.handle_message(session, "हाँ, दर्ज करें")
    print("\nfinal reply:", r2["reply"])
    print("stage:", session.stage)

    assert session.stage == "DONE"
    assert session.filed_complaint_id
    filed_ids.append(session.filed_complaint_id)
    assert "CRG-2026-" in r2["reply"]
    assert "State Electricity Distribution Board" in r2["reply"]

    with Session(engine) as s:
        row = s.get(Complaint, session.filed_complaint_id)
        assert row.language == "hi"
        assert row.category_id == "electricity"
        # English-normalized summary — no Devanagari characters
        assert all(ord(ch) < 0x0900 for ch in row.english_summary), row.english_summary
        print("english_summary:", row.english_summary)
        print("pincode_or_area:", row.pincode_or_area)
        assert len(list(row.embedding)) == 384
        assert row.base_priority >= 6.0
        live = compute_live_priority(row)
        assert live >= row.base_priority
        assert row.transcript[0]["role"] == "user"  # original Hindi transcript preserved
