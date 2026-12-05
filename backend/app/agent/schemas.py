from typing import Literal

from pydantic import BaseModel, Field

Language = Literal["en", "hi"]

Stage = Literal[
    "LANGUAGE_SELECT",
    "AWAITING_FIRST_MESSAGE",
    "IDENTIFYING_CATEGORY",
    "GATHERING_FIELDS",
    "CONFIRMING",
    "DONE",
]


class SessionState(BaseModel):
    session_id: str
    language: Language = "en"
    stage: Stage = "AWAITING_FIRST_MESSAGE"
    category: str | None = None
    subcategory: str | None = None
    collected_fields: dict[str, str] = Field(default_factory=dict)
    missing_required_fields: list[str] = Field(default_factory=list)
    transcript: list[dict] = Field(default_factory=list)
    raw_notes: dict[str, str] = Field(default_factory=dict)
    clarifying_rounds: int = 0
    awaiting_chip_selection: bool = False
    gathering_rounds: int = 0
    filed_complaint_id: str | None = None
    filed_department: str | None = None
    filed_sla_days: int | None = None
