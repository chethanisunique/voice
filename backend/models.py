"""
Pydantic models (request/response) shared across routes.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# ── Requests ────────────────────────────────────────────────────────────────

class StartCallRequest(BaseModel):
    language: Literal["en", "hi", "te"] = "en"
    consent: bool


class TurnRequest(BaseModel):
    user_text: str = Field(..., min_length=1, max_length=4000)


# ── Responses ────────────────────────────────────────────────────────────────

class StartCallResponse(BaseModel):
    call_id: str
    greeting_text: str
    greeting_audio_base64: str
    audio_mime: str


class TurnResponse(BaseModel):
    bot_text: str
    bot_audio_base64: str
    audio_mime: str
    should_end: bool
    degraded: bool = False
    error: str | None = None


class EndCallResponse(BaseModel):
    call_id: str
    summary: str
    requirements: list[str]
    objections: list[str]
    next_steps: list[str]
    status: str
    recording_url: str


CallStatus = Literal[
    "Converted",
    "Interested",
    "Follow-up Required",
    "Not Interested",
    "Demo Requested",
    "No Response",
]


class CallListItem(BaseModel):
    id: str
    created_at: datetime
    language: str
    duration_seconds: float | None
    status: str | None
    summary: str | None


class MessageItem(BaseModel):
    role: Literal["bot", "customer"]
    text: str
    timestamp: datetime


class CallDetail(BaseModel):
    id: str
    created_at: datetime
    language: str
    duration_seconds: float | None
    status: str | None
    summary: str | None
    requirements: list[str] | None
    objections: list[str] | None
    next_steps: list[str] | None
    recording_url: str | None
    transcript: list[MessageItem]


class ProductResponse(BaseModel):
    name: str
    tagline: str
    description: str


class HealthResponse(BaseModel):
    status: str
    storage: str
    tts_provider: str
    llm_ok: bool
    tts_ok: bool
    model: str
    last_llm_error: str | None = None
