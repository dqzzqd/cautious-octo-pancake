from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AnonymousParticipantIn(BaseModel):
    mode: str = "manual"
    is_demo: bool = False


class ParticipantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    mode: str
    is_demo: bool
    prefs: dict
    created_at: datetime


class HealthSummaryIn(BaseModel):
    date: str
    source_type: str
    source_name: str
    payload: dict[str, Any] = Field(default_factory=dict)
    time_range: dict[str, Any] | None = None
    missing_fields: list[str] = Field(default_factory=list)
    quality_note: str | None = None


class SymptomEventIn(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)
    raw_text: str | None = None
    recorded_at: datetime | None = None
    confirmed: bool = True
    source_type: str = "user_report"
    source_name: str = "用户自报"


class AgentTurnIn(BaseModel):
    text: str = ""
    session_id: str | None = None
    confirm_symptoms: dict[str, Any] | None = None
    selected_action_id: str | None = None
    feedback: str | None = None
    feedback_note: str | None = None


class ActionRecordIn(BaseModel):
    recommendation_id: str | None = None
    option_id: str
    status: str = "completed"
    started_at: datetime | None = None
    completed_at: datetime | None = None


class FeedbackIn(BaseModel):
    recommendation_id: str | None = None
    action_id: int | None = None
    feeling: str
    note: str | None = None


class ConsentIn(BaseModel):
    scope: str
    granted: bool = True
