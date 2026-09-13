import uuid
from threading import Lock

from app.agent.schemas import SessionState

_SESSIONS: dict[str, SessionState] = {}
_LOCK = Lock()


def create_session(language: str) -> SessionState:
    session = SessionState(
        session_id=uuid.uuid4().hex,
        language=language,
        stage="AWAITING_FIRST_MESSAGE",
    )
    with _LOCK:
        _SESSIONS[session.session_id] = session
    return session


def get_session(session_id: str) -> SessionState | None:
    with _LOCK:
        return _SESSIONS.get(session_id)


def reset_sessions() -> None:
    """Test helper — wipes all in-memory sessions."""
    with _LOCK:
        _SESSIONS.clear()
