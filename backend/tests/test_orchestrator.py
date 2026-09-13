from app.agent import orchestrator as orch_mod
from app.agent import sessions
from app.agent.orchestrator import ConversationOrchestrator
from app.providers.base import ProviderUnavailable

from app.knowledge import loader
from app.services.complaint_service import ComplaintResult

from tests.conftest import FakeLLM, fresh_session, scripted_tool_call


def _fake_filing(session) -> ComplaintResult:
    dept = loader.get_department(session.category)
    return ComplaintResult(
        complaint_id="CRG-2026-48213",
        department=dept["department"],
        sla_days=dept["sla_days"],
    )


def _orch(script) -> tuple[ConversationOrchestrator, FakeLLM]:
    fake = FakeLLM(script)
    return ConversationOrchestrator(llm_provider=fake, filing_fn=_fake_filing), fake


def test_awaiting_first_message_locks_category_and_fast_paths_to_confirming():
    session = fresh_session()
    assert session.stage == "AWAITING_FIRST_MESSAGE"

    orch, fake = _orch([
        scripted_tool_call("extract_category", {
            "category_id": "electricity",
            "subcategory": "power_outage",
            "confidence": 0.95,
            "extracted_fields": {"location_note": "MG Road Sector 4", "since": "last night"},
            "clarifying_question": "",
        }),
        scripted_tool_call("extract_fields", {
            "extracted_fields": {"location": "MG Road Sector 4", "duration": "since last night"},
            "next_utterance": "",
        }),
    ])
    result = orch.handle_message(session, "No power in my area since last night, I live in MG Road Sector 4")

    assert session.category == "electricity"
    assert session.subcategory == "power_outage"
    assert session.raw_notes, "stage-1 notes must be stashed"
    assert session.collected_fields["location"] == "MG Road Sector 4"
    assert session.collected_fields["duration"] == "since last night"
    assert session.missing_required_fields == []
    assert session.stage == "CONFIRMING"
    assert "To confirm" in result["reply"]
    assert "Electricity Supply" in result["reply"]
    # exactly two LLM calls: stage-1 + immediate stage-2 mapping
    assert len(fake.calls) == 2


def test_low_confidence_clarifies_then_escalates_to_chips():
    session = fresh_session()
    orch, fake = _orch([
        scripted_tool_call("extract_category", {
            "category_id": "", "subcategory": "", "confidence": 0.2,
            "extracted_fields": {}, "clarifying_question": "Which department is this about?",
        }),
        scripted_tool_call("extract_category", {
            "category_id": "", "subcategory": "", "confidence": 0.1,
            "extracted_fields": {}, "clarifying_question": "",
        }),
    ])
    r1 = orch.handle_message(session, "something odd happened")
    assert session.stage == "IDENTIFYING_CATEGORY"
    assert r1["reply"] == "Which department is this about?"
    assert r1["category_chips"] is None

    r2 = orch.handle_message(session, "I told you, it's complicated")
    assert session.awaiting_chip_selection is True
    r2_chips = r2["category_chips"]
    assert r2_chips
    assert len(r2_chips) == 10
    assert {c["id"] for c in r2_chips} == {
        "pension", "banking", "income_tax", "railways", "police",
        "municipal", "electricity", "pds", "labour", "passport",
    }
    assert r2["reply"] == "Please pick the closest category:"


def test_chip_lock_is_deterministic_no_llm():
    session = fresh_session()
    orch, fake = _orch([])
    result = orch.lock_category(session, "police")

    assert session.category == "police"
    assert session.stage == "GATHERING_FIELDS"
    assert session.missing_required_fields == ["location", "date_time"]
    assert result["reply"] == "Where exactly did this incident happen (area, city)?"
    assert len(fake.calls) == 0


def test_gathering_fills_fields_then_confirms():
    session = fresh_session()
    orch, _ = _orch([])
    orch.lock_category(session, "banking")

    orch2, fake2 = _orch([
        scripted_tool_call("extract_fields", {
            "extracted_fields": {"bank_name": "SBI"},
            "next_utterance": "Got it. When did this happen?",
        }),
        scripted_tool_call("extract_fields", {
            "extracted_fields": {"when_occurred": "12 August 2026"},
            "next_utterance": "Thanks.",
        }),
    ])
    r1 = orch2.handle_message(session, "It happened at SBI")
    assert session.collected_fields["bank_name"] == "SBI"
    assert session.missing_required_fields == ["when_occurred"]
    assert session.stage == "GATHERING_FIELDS"
    assert r1["reply"] == "Got it. When did this happen?"

    r2 = orch2.handle_message(session, "On 12 August 2026")
    assert session.missing_required_fields == []
    assert session.stage == "CONFIRMING"
    assert "Banking & Financial Services" in r2["reply"]
    assert "12 August 2026" in r2["reply"]


def test_confirm_yes_files_templated_done_reply():
    session = fresh_session()
    orch, _ = _orch([])
    orch.lock_category(session, "electricity")
    session.collected_fields.update({"location": "MG Road", "duration": "2 days"})
    session.missing_required_fields = []
    session.stage = "CONFIRMING"

    orch2, _ = _orch([
        scripted_tool_call("confirm_intent", {"action": "confirm", "field_key": "", "corrected_value": ""}),
    ])
    result = orch2.handle_message(session, "Yes, please file it")

    assert session.stage == "DONE"
    assert session.filed_complaint_id.startswith("CRG-2026-")
    assert "State Electricity Distribution Board" in result["reply"]
    assert "5 days" in result["reply"]
    assert result["reply"] == (
        "Your complaint has been filed. ID: {}, Department: State Electricity Distribution Board, "
        "Expected resolution: 5 days.".format(session.filed_complaint_id)
    )


def test_confirm_correction_returns_to_gathering():
    session = fresh_session()
    orch, _ = _orch([])
    orch.lock_category(session, "electricity")
    session.collected_fields.update({"location": "MG Road", "duration": "2 days"})
    session.missing_required_fields = []
    session.stage = "CONFIRMING"

    orch2, _ = _orch([
        scripted_tool_call("confirm_intent", {"action": "correct", "field_key": "location", "corrected_value": "Sector 7"}),
    ])
    result = orch2.handle_message(session, "Actually the location is Sector 7")

    assert session.collected_fields["location"] == "Sector 7"
    assert session.stage == "CONFIRMING"
    assert "Sector 7" in result["reply"]


def test_provider_failure_returns_network_error_and_keeps_stage():
    session = fresh_session()
    orch, _ = _orch([])
    orch.lock_category(session, "police")
    stage_before = session.stage

    orch2, _ = _orch([ProviderUnavailable("groq down")])
    result = orch2.handle_message(session, "near MG Road")

    assert result["reply"] == "Sorry, I'm having trouble right now — please try again in a moment."
    assert session.stage == stage_before
    assert result["stage"] == stage_before


def test_done_session_replies_templated():
    session = fresh_session()
    orch, _ = _orch([])
    orch.lock_category(session, "pds")
    session.stage = "DONE"
    session.filed_complaint_id = "CRG-2026-12345"

    orch2, fake2 = _orch([])
    result = orch2.handle_message(session, "hello again")

    assert "new session" in result["reply"]
    assert session.stage == "DONE"
    assert len(fake2.calls) == 0


def test_invalid_category_id_treated_as_uncertain():
    session = fresh_session()
    orch, _ = _orch([
        scripted_tool_call("extract_category", {
            "category_id": "space_aliens", "subcategory": "", "confidence": 0.99,
            "extracted_fields": {}, "clarifying_question": "Which department is this about?",
        }),
        scripted_tool_call("extract_category", {
            "category_id": "", "subcategory": "", "confidence": 0.0,
            "extracted_fields": {}, "clarifying_question": "Which area?",
        }),
    ])
    r1 = orch.handle_message(session, "weird invented category test")
    assert session.category is None
    assert session.stage == "IDENTIFYING_CATEGORY"
    assert r1["reply"] == "Which department is this about?"

    r2 = orch.handle_message(session, "it is really about aliens")
    assert session.awaiting_chip_selection is True
    assert r2["reply"] == "Please pick the closest category:"
    assert len(r2["category_chips"]) == 10


def test_gathering_cap_jumps_to_confirming():
    session = fresh_session()
    orch, _ = _orch([])
    orch.lock_category(session, "police")

    script = [scripted_tool_call("extract_fields", {
        "extracted_fields": {},
        "next_utterance": "Please give more details.",
    }) for _ in range(9)]
    orch2, _ = _orch(script)
    for _ in range(8):
        orch2.handle_message(session, "I already told you everything")
    # 8th gathering round passed cap -> CONFIRMING summary
    assert session.stage == "CONFIRMING"


def test_transcript_records_both_sides():
    session = fresh_session()
    orch, _ = _orch([])
    orch.lock_category(session, "police")
    orch2, _ = _orch([
        scripted_tool_call("extract_fields", {
            "extracted_fields": {"location": "MG Road"},
            "next_utterance": "When did it happen?",
        }),
    ])
    orch2.handle_message(session, "MG Road, near the metro")
    roles = [m["role"] for m in session.transcript]
    assert roles == ["user", "assistant"]
    assert session.transcript[0]["content"].startswith("MG Road")
    assert sessions.get_session(session.session_id) is session


def test_singleton_accessor_shared_instance():
    a = orch_mod.get_orchestrator()
    b = orch_mod.get_orchestrator()
    assert a is b
