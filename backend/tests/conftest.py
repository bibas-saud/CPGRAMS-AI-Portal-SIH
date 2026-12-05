import pytest

from app.agent import sessions

TEST_OFFICER_PASSCODE = "test-officer-passcode"


@pytest.fixture(autouse=True)
def _configure_officer_passcode(monkeypatch):
    """Keep officer tests authenticated without relying on a developer .env."""
    from app.config import settings

    monkeypatch.setattr(settings, "officer_passcode", TEST_OFFICER_PASSCODE)


class FakeLLM:
    """Scripted LLMProvider: pops one scripted response per chat() call."""

    def __init__(self, script: list[dict] | None = None):
        self.script = list(script or [])
        self.calls: list[dict] = []

    def chat(self, messages, tools=None, tool_choice="auto"):
        self.calls.append({"messages": messages, "tools": tools, "tool_choice": tool_choice})
        if not self.script:
            raise AssertionError("FakeLLM script exhausted")
        entry = self.script.pop(0)
        if isinstance(entry, Exception):
            raise entry
        return entry


def scripted_tool_call(name: str, arguments: dict) -> dict:
    return {"content": None, "tool_calls": [{"name": name, "arguments": arguments}]}


def fresh_session(language: str = "en"):
    sessions.reset_sessions()
    return sessions.create_session(language)


@pytest.fixture()
def clean_complaints_table():
    """Snapshot → wipe → test → restore the complaints table.

    Suites that need a deterministic empty table (exact priorities, isolated
    duplicate clusters) use this so seeded demo data survives the test run.
    """
    from sqlalchemy.orm import Session as SASession

    from app.db import engine
    from app.models import Complaint

    with SASession(engine) as s:
        snapshot = [
            {c.name: getattr(r, c.name) for c in Complaint.__table__.columns}
            for r in s.query(Complaint).all()
        ]
        s.query(Complaint).delete()
        s.commit()
    yield
    with SASession(engine) as s:
        s.query(Complaint).delete()
        s.commit()
        for d in snapshot:
            s.add(Complaint(**d))
        s.commit()
