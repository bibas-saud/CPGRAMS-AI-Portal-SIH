from app.agent import prompts
from app.agent.prompts import CONFIRM_INTENT_TOOL, EXTRACT_CATEGORY_TOOL, EXTRACT_FIELDS_TOOL, t
from app.agent.schemas import SessionState
from app.knowledge import loader
from app.providers.base import LLMProvider, ProviderUnavailable
from app.providers.factory import get_llm_provider, get_stt_provider
from app.services import complaint_service

CONFIDENCE_THRESHOLD = 0.6
MAX_CLARIFYING_ROUNDS = 2
MAX_GATHERING_ROUNDS = 8
TRANSCRIPT_WINDOW = 12


def _first_missing_question(session: SessionState) -> str:
    if not session.missing_required_fields:
        return ""
    key = session.missing_required_fields[0]
    for f in loader.fields_for(session.category):
        if f["key"] == key:
            return f["question_en"] if session.language == "en" else f["question_hi"]
    return ""


def _confirm_summary(session: SessionState) -> str:
    cat = loader.category_by_id(session.category)
    sub_name = ""
    if session.subcategory:
        for s in cat["subcategories"]:
            if s["id"] == session.subcategory:
                sub_name = s["en"] if session.language == "en" else s["hi"]
        sub_name = f"\nSub-category: {sub_name}" if session.language == "en" else f"\nउप-श्रेणी: {sub_name}"
    fields = "; ".join(
        f"{loader.field_label(k, session.language)}: {v}"
        for k, v in session.collected_fields.items()
    ) or ("(none)" if session.language == "en" else "(कोई नहीं)")
    return t("confirm_summary", session.language, category=cat["name_en"] if session.language == "en" else cat["name_hi"], subcategory=sub_name, fields=fields)


def _confirmation_payload(session: SessionState) -> dict:
    """Structured confirmation data for the chat UI (localized labels)."""
    return {
        "category_id": session.category,
        "category_name": loader.category_name(session.category, session.language),
        "subcategory_id": session.subcategory,
        "subcategory_name": loader.subcategory_name(
            session.category, session.subcategory, session.language
        ),
        "fields": [
            {
                "key": key,
                "label": loader.field_label(key, session.language),
                "value": value,
            }
            for key, value in session.collected_fields.items()
        ],
    }


def _filed_payload(session: SessionState) -> dict | None:
    if not session.filed_complaint_id:
        return None
    return {
        "complaint_id": session.filed_complaint_id,
        "department": session.filed_department or "",
        "sla_days": session.filed_sla_days or 0,
    }


class ConversationOrchestrator:
    """State machine powering /chat/message and /chat/audio identically (Section 6)."""

    def __init__(self, llm_provider: LLMProvider | None = None, filing_fn=None):
        self._llm = llm_provider
        self._filing_fn = filing_fn

    @property
    def llm(self) -> LLMProvider:
        return self._llm if self._llm is not None else get_llm_provider()

    def _llm_context(self, session: SessionState) -> list[dict]:
        tail = session.transcript[-TRANSCRIPT_WINDOW:]
        return tail

    def handle_message(self, session: SessionState, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            return {
                "reply": t("ask_more", session.language),
                "stage": session.stage,
                "category_chips": None,
            }
        if session.stage == "DONE":
            reply = t("session_done", session.language)
            return {
                "reply": reply,
                "stage": session.stage,
                "category_chips": None,
                "filed_complaint": _filed_payload(session),
            }
        if session.stage == "AWAITING_FIRST_MESSAGE":
            session.stage = "IDENTIFYING_CATEGORY"

        session.transcript.append({"role": "user", "content": text})
        try:
            if session.stage in ("AWAITING_FIRST_MESSAGE", "IDENTIFYING_CATEGORY"):
                result = self._stage_identify(session, text)
            elif session.stage == "GATHERING_FIELDS":
                result = self._stage_gather(session, text)
            elif session.stage == "CONFIRMING":
                result = self._stage_confirm(session, text)
            else:  # pragma: no cover - exhaustive over the stage enum
                result = {"reply": t("ask_more", session.language), "stage": session.stage, "category_chips": None}
        except ProviderUnavailable:
            reply = loader.get_string("network_error", session.language)
            result = {"reply": reply, "stage": session.stage, "category_chips": None}

        if session.stage == "CONFIRMING":
            result["confirmation"] = _confirmation_payload(session)
        elif session.stage == "DONE":
            result["filed_complaint"] = _filed_payload(session)

        session.transcript.append({"role": "assistant", "content": result["reply"]})
        return result

    def handle_audio(self, session: SessionState, audio_bytes: bytes, mime_type: str) -> dict:
        try:
            text = get_stt_provider().transcribe(audio_bytes, mime_type, language=session.language)
        except ProviderUnavailable:
            reply = loader.get_string("network_error", session.language)
            return {"reply": reply, "stage": session.stage, "category_chips": None, "user_text": ""}
        if not text.strip():
            return {"reply": t("stt_empty", session.language), "stage": session.stage, "category_chips": None, "user_text": ""}
        result = self.handle_message(session, text)
        result["user_text"] = text
        return result

    # ----- Stage 1: IDENTIFYING_CATEGORY ---------------------------------

    def _stage_identify(self, session: SessionState, text: str) -> dict:
        out = self.llm.chat(
            [{"role": "system", "content": prompts.stage1_system(session.language)}] + self._llm_context(session),
            tools=[EXTRACT_CATEGORY_TOOL],
            tool_choice={"type": "function", "function": {"name": "extract_category"}},
        )
        tc = (out.get("tool_calls") or [None])[0]
        args = tc["arguments"] if tc and tc.get("name") == "extract_category" else {}

        category_id = (args.get("category_id") or "").strip() if isinstance(args, dict) else ""
        confidence = args.get("confidence") if isinstance(args, dict) else None
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.0
        clarifying_q = (args.get("clarifying_question") or "").strip() if isinstance(args, dict) else ""
        extracted = args.get("extracted_fields") if isinstance(args, dict) else {}
        if not isinstance(extracted, dict):
            extracted = {}
        for k, v in extracted.items():
            if v is not None and str(v).strip():
                session.raw_notes[str(k)] = str(v).strip()

        if category_id in loader.category_ids() and confidence >= CONFIDENCE_THRESHOLD:
            subcategory_id = (args.get("subcategory") or "").strip() if isinstance(args, dict) else ""
            if subcategory_id not in loader.subcategory_ids(category_id):
                subcategory_id = None
            self._lock_category(session, category_id, subcategory_id)
            if session.stage == "CONFIRMING":
                return {"reply": _confirm_summary(session), "stage": session.stage, "category_chips": None}
            # Fast path failed to cover all required fields -> continue Stage 2 on this same message.
            return self._stage_gather(session, text)

        # Uncertain round
        session.clarifying_rounds += 1
        if session.clarifying_rounds >= MAX_CLARIFYING_ROUNDS:
            session.awaiting_chip_selection = True
            return {
                "reply": loader.get_string("pick_category", session.language),
                "stage": session.stage,
                "category_chips": self._category_chips(),
            }
        reply = clarifying_q or out.get("content") or t("ask_more", session.language)
        return {"reply": reply, "stage": session.stage, "category_chips": None}

    @staticmethod
    def _category_chips() -> list[dict]:
        return [{"id": c["id"], "name_en": c["name_en"], "name_hi": c["name_hi"]} for c in loader.categories()]

    def _lock_category(self, session: SessionState, category_id: str, subcategory_id: str | None = None) -> None:
        session.category = category_id
        session.subcategory = subcategory_id
        session.awaiting_chip_selection = False
        session.clarifying_rounds = 0
        session.missing_required_fields = [
            k for k in loader.required_fields(category_id)
            if k not in session.collected_fields
        ]
        session.stage = "CONFIRMING" if not session.missing_required_fields else "GATHERING_FIELDS"

    def lock_category(self, session: SessionState, category_id: str) -> dict:
        """Deterministic category lock from the frontend chips — no LLM (Section 6)."""
        if category_id not in loader.category_ids():
            return {
                "reply": loader.get_string("pick_category", session.language),
                "stage": session.stage,
                "category_chips": self._category_chips(),
            }
        self._lock_category(session, category_id)
        if session.stage == "CONFIRMING":
            reply = _confirm_summary(session)
        else:
            reply = _first_missing_question(session)
        result = {"reply": reply, "stage": session.stage, "category_chips": None}
        if session.stage == "CONFIRMING":
            result["confirmation"] = _confirmation_payload(session)
        return result

    # ----- Stage 2: GATHERING_FIELDS -------------------------------------

    def _stage_gather(self, session: SessionState, text: str) -> dict:
        session.gathering_rounds += 1
        if session.gathering_rounds >= MAX_GATHERING_ROUNDS:
            session.stage = "CONFIRMING"
            return {"reply": _confirm_summary(session), "stage": session.stage, "category_chips": None}

        out = self.llm.chat(
            [{"role": "system", "content": prompts.stage2_system(
                session.language, session.category, session.collected_fields,
                session.missing_required_fields, session.raw_notes)}] + self._llm_context(session),
            tools=[EXTRACT_FIELDS_TOOL],
            tool_choice={"type": "function", "function": {"name": "extract_fields"}},
        )
        tc = (out.get("tool_calls") or [None])[0]
        args = tc["arguments"] if tc and tc.get("name") == "extract_fields" else {}

        allowed = set(loader.all_field_keys(session.category))
        extracted = args.get("extracted_fields") if isinstance(args, dict) else {}
        if isinstance(extracted, dict):
            for k, v in extracted.items():
                if k in allowed and v is not None and str(v).strip():
                    session.collected_fields[k] = str(v).strip()

        session.missing_required_fields = [
            k for k in loader.required_fields(session.category)
            if k not in session.collected_fields
        ]
        if not session.missing_required_fields:
            session.stage = "CONFIRMING"
            return {"reply": _confirm_summary(session), "stage": session.stage, "category_chips": None}

        reply = (args.get("next_utterance") or "").strip() if isinstance(args, dict) else ""
        if not reply:
            reply = _first_missing_question(session)
        return {"reply": reply, "stage": session.stage, "category_chips": None}

    # ----- Stage 3/4: CONFIRMING -> DONE ---------------------------------

    def _stage_confirm(self, session: SessionState, text: str) -> dict:
        summary = _confirm_summary(session)
        out = self.llm.chat(
            [{"role": "system", "content": prompts.confirm_intent_system(session.language, summary)}] + self._llm_context(session),
            tools=[CONFIRM_INTENT_TOOL],
            tool_choice={"type": "function", "function": {"name": "confirm_intent"}},
        )
        tc = (out.get("tool_calls") or [None])[0]
        args = tc["arguments"] if tc and tc.get("name") == "confirm_intent" else {}
        action = (args.get("action") or "").strip() if isinstance(args, dict) else ""

        if action == "confirm":
            filed = (self._filing_fn or complaint_service.file_complaint)(session)
            session.stage = "DONE"
            session.filed_complaint_id = filed.complaint_id
            session.filed_department = filed.department
            session.filed_sla_days = filed.sla_days
            reply = loader.get_string("confirmed", session.language).format(
                id=filed.complaint_id, dept=filed.department, sla=filed.sla_days
            )
            return {
                "reply": reply,
                "stage": session.stage,
                "category_chips": None,
                "filed_complaint": _filed_payload(session),
            }

        if action == "correct":
            field_key = (args.get("field_key") or "").strip()
            corrected_value = (args.get("corrected_value") or "").strip()
            if field_key in set(loader.all_field_keys(session.category)):
                if corrected_value:
                    session.collected_fields[field_key] = corrected_value
                elif field_key in session.collected_fields:
                    del session.collected_fields[field_key]
            session.missing_required_fields = [
                k for k in loader.required_fields(session.category)
                if k not in session.collected_fields
            ]
            if session.missing_required_fields:
                session.stage = "GATHERING_FIELDS"
                reply = t("correct_field", session.language, field=field_key or _first_missing_question(session))
            else:
                session.stage = "CONFIRMING"
                reply = _confirm_summary(session)
            return {"reply": reply, "stage": session.stage, "category_chips": None}

        reply = t("confirm_repeat", session.language)
        return {"reply": reply, "stage": session.stage, "category_chips": None}


_default_orchestrator: ConversationOrchestrator | None = None


def get_orchestrator() -> ConversationOrchestrator:
    global _default_orchestrator
    if _default_orchestrator is None:
        _default_orchestrator = ConversationOrchestrator()
    return _default_orchestrator
