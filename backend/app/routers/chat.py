from typing import Literal

from fastapi import APIRouter, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.agent import sessions
from app.agent.orchestrator import get_orchestrator

router = APIRouter()


class SessionCreateRequest(BaseModel):
    language: Literal["en", "hi"]


class SessionResponse(BaseModel):
    session_id: str
    stage: str


class ConfirmationField(BaseModel):
    key: str
    label: str
    value: str


class ConfirmationPayload(BaseModel):
    category_id: str
    category_name: str
    subcategory_id: str | None = None
    subcategory_name: str | None = None
    fields: list[ConfirmationField] = Field(default_factory=list)


class FiledComplaint(BaseModel):
    complaint_id: str
    department: str
    sla_days: int


class MessageRequest(BaseModel):
    session_id: str
    text: str = Field(min_length=1, max_length=4000)


class MessageResponse(BaseModel):
    reply: str
    stage: str
    category_chips: list[dict] | None = None
    confirmation: ConfirmationPayload | None = None
    filed_complaint: FiledComplaint | None = None


class AudioResponse(MessageResponse):
    user_text: str


@router.post("/chat/session", response_model=SessionResponse)
def create_chat_session(body: SessionCreateRequest):
    session = sessions.create_session(body.language)
    return {"session_id": session.session_id, "stage": session.stage}


@router.post("/chat/message", response_model=MessageResponse)
def send_chat_message(body: MessageRequest):
    session = sessions.get_session(body.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="unknown session_id")
    return get_orchestrator().handle_message(session, body.text)


@router.post("/chat/category", response_model=MessageResponse)
def lock_chat_category(body: MessageRequest):
    """Deterministic category lock for the escalation chips (no LLM)."""
    session = sessions.get_session(body.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="unknown session_id")
    return get_orchestrator().lock_category(session, body.text.strip())


@router.post("/chat/audio", response_model=AudioResponse)
async def send_chat_audio(file: UploadFile, session_id: str = Form(...)):
    session = sessions.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="unknown session_id")
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/webm"
    return get_orchestrator().handle_audio(session, audio_bytes, mime_type)
