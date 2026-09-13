import pytest

from app.config import settings

pytestmark = pytest.mark.skipif(
    not settings.groq_api_key, reason="GROQ_API_KEY not set"
)

from app.agent.orchestrator import ConversationOrchestrator  # noqa: E402

from tests.conftest import fresh_session  # noqa: E402


def test_live_hindi_first_message():
    """Real Groq: Hindi complaint -> category locked, reply stays in Hindi."""
    session = fresh_session("hi")
    orch = ConversationOrchestrator()
    result = orch.handle_message(
        session,
        "मेरे इलाके में कल रात से बिजली गुल है, मैं एमजी रोड सेक्टर 4 में रहता हूँ",
    )
    print("\nstage:", session.stage)
    print("category:", session.category, "| subcategory:", session.subcategory)
    print("raw_notes:", session.raw_notes)
    print("collected:", session.collected_fields)
    print("reply:", result["reply"])

    assert session.category == "electricity"
    assert session.stage in ("GATHERING_FIELDS", "CONFIRMING")
    assert any(ord(ch) > 127 for ch in result["reply"]), "reply must be in Hindi"
