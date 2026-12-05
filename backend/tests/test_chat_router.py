import io

from fastapi.testclient import TestClient

from app.agent import orchestrator as orch_mod
from app.agent.orchestrator import ConversationOrchestrator
from app.main import app
from app.providers.base import ProviderUnavailable

from tests.conftest import FakeLLM, scripted_tool_call

client = TestClient(app)


def _install_orchestrator(script: list) -> FakeLLM:
    fake = FakeLLM(script)
    orch_mod._default_orchestrator = ConversationOrchestrator(llm_provider=fake)
    return fake


def teardown_function():
    orch_mod._default_orchestrator = None


def test_create_session_endpoint():
    resp = client.post("/chat/session", json={"language": "hi"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["stage"] == "AWAITING_FIRST_MESSAGE"
    assert data["session_id"]


def test_create_session_rejects_bad_language():
    resp = client.post("/chat/session", json={"language": "fr"})
    assert resp.status_code == 422


def test_message_unknown_session_404():
    resp = client.post("/chat/message", json={"session_id": "nope", "text": "hi"})
    assert resp.status_code == 404


def test_message_full_mocked_flow():
    _install_orchestrator([
        scripted_tool_call("extract_category", {
            "category_id": "police", "subcategory": "", "confidence": 0.9,
            "extracted_fields": {}, "clarifying_question": "",
        }),
        scripted_tool_call("extract_fields", {
            "extracted_fields": {"location": "MG Road", "date_time": "12 Aug, 3pm"},
            "next_utterance": "Anything else?",
        }),
    ])
    s = client.post("/chat/session", json={"language": "en"}).json()
    r1 = client.post("/chat/message", json={"session_id": s["session_id"], "text": "Police misbehavior near MG Road on 12 Aug around 3pm"}).json()
    assert r1["stage"] == "CONFIRMING"
    assert "Police & Law and Order" in r1["reply"]
    assert r1["confirmation"]["category_name"] == "Police & Law and Order"
    labels = {field["key"]: field["label"] for field in r1["confirmation"]["fields"]}
    assert labels["location"] == "Location"
    assert labels["date_time"] == "Date & time"


def test_category_chips_endpoint_locks_without_llm():
    _install_orchestrator([])
    s = client.post("/chat/session", json={"language": "en"}).json()
    r = client.post("/chat/category", json={"session_id": s["session_id"], "text": "municipal"}).json()
    assert r["stage"] == "GATHERING_FIELDS"
    assert r["reply"] == "What is the exact address, area or nearest landmark?"


def test_audio_endpoint_mocks_stt_and_uses_orchestrator(monkeypatch):
    script = [
        scripted_tool_call("extract_category", {
            "category_id": "electricity", "subcategory": "", "confidence": 0.9,
            "extracted_fields": {}, "clarifying_question": "",
        }),
        scripted_tool_call("extract_fields", {
            "extracted_fields": {"location": "MG Road", "duration": "2 hours"},
            "next_utterance": "ok",
        }),
    ]
    fake = _install_orchestrator(script)

    def fake_transcribe(audio_bytes, mime_type, language="en"):
        assert language == "hi"
        return "मेरे इलाके में बिजली गुल है"

    monkeypatch.setattr(orch_mod, "get_stt_provider", lambda: type("S", (), {"transcribe": staticmethod(fake_transcribe)})())
    s = client.post("/chat/session", json={"language": "hi"}).json()

    resp = client.post(
        "/chat/audio",
        files={"file": ("clip.webm", io.BytesIO(b"fakebytes"), "audio/webm")},
        data={"session_id": s["session_id"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["user_text"] == "मेरे इलाके में बिजली गुल है"
    assert data["stage"] == "CONFIRMING"
    assert len(fake.calls) == 2


def test_audio_stt_failure_degrades_to_network_error(monkeypatch):
    _install_orchestrator([])

    def raising_transcribe(audio_bytes, mime_type, language="en"):
        raise ProviderUnavailable("groq down")

    monkeypatch.setattr(orch_mod, "get_stt_provider", lambda: type("S", (), {"transcribe": staticmethod(raising_transcribe)})())
    s = client.post("/chat/session", json={"language": "hi"}).json()
    resp = client.post(
        "/chat/audio",
        files={"file": ("clip.webm", io.BytesIO(b"fakebytes"), "audio/webm")},
        data={"session_id": s["session_id"]},
    )
    data = resp.json()
    assert data["reply"] == "क्षमा करें, अभी कुछ तकनीकी समस्या है — कृपया थोड़ी देर में पुनः प्रयास करें।"
    assert data["user_text"] == ""
    assert data["stage"] == "AWAITING_FIRST_MESSAGE"


def test_health_endpoint():
    assert client.get("/health").json() == {"status": "ok"}
