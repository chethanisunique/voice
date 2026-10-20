"""
Routes: /api/calls (start, turn, end, list, detail)
"""

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from config import get_settings
from models import (
    CallDetail,
    CallListItem,
    EndCallResponse,
    MessageItem,
    StartCallRequest,
    StartCallResponse,
    TurnRequest,
    TurnResponse,
)
from services import llm as llm_service
from services import storage
from services import tts as tts_service

logger = logging.getLogger(__name__)
settings = get_settings()
router = APIRouter(prefix="/api/calls", tags=["calls"])


# ── POST /api/calls/start ─────────────────────────────────────────────────────

@router.post("/start", response_model=StartCallResponse)
async def start_call(body: StartCallRequest):
    if not body.consent:
        raise HTTPException(status_code=400, detail="consent must be true to start a call.")

    call_id = str(uuid.uuid4())
    storage.create_call(call_id, body.language)

    # Generate greeting (non-blocking with timeout)
    try:
        greeting_text = await asyncio.wait_for(
            asyncio.to_thread(llm_service.generate_greeting, body.language),
            timeout=20.0
        )
    except Exception as e:
        logger.warning(f"Greeting LLM timed out or failed ({e}); using instant fallback")
        greeting_text = "Hi, I'm Aria from FlowDesk. Do you have a moment to chat?"

    # Persist bot greeting
    storage.add_message(call_id, "bot", greeting_text)

    # Synthesize greeting audio
    try:
        audio_b64, audio_mime = await tts_service.synthesize(greeting_text, body.language)
    except Exception as e:
        logger.error(f"Greeting TTS failed: {e}")
        audio_b64, audio_mime = "", "audio/wav"

    return StartCallResponse(
        call_id=call_id,
        greeting_text=greeting_text,
        greeting_audio_base64=audio_b64,
        audio_mime=audio_mime,
    )


# ── POST /api/calls/{id}/turn ─────────────────────────────────────────────────

@router.post("/{call_id}/turn", response_model=TurnResponse)
async def call_turn(call_id: str, body: TurnRequest):
    call = storage.get_call(call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found.")

    lang = call.get("language", "en")
    fallback_text = "Sorry, could you repeat that?"

    try:
        # Persist customer message
        try:
            storage.add_message(call_id, "customer", body.user_text)
        except Exception as e:
            logger.error(f"Failed to persist customer message: {e}")

        # Load full history for context
        try:
            messages = storage.get_messages(call_id)
            history = [{"role": m["role"], "text": m["text"]} for m in messages[:-1]]  # exclude just-added
        except Exception as e:
            logger.error(f"Failed to load history: {e}")
            history = []

        degraded = False
        error_msg = None

        # Generate LLM reply (non-blocking with timeout)
        try:
            bot_text, should_end = await asyncio.wait_for(
                asyncio.to_thread(llm_service.generate_reply, lang, history, body.user_text),
                timeout=20.0
            )
        except Exception as e:
            logger.error(f"[LLM ERROR] /turn LLM call failed or timed out: {e}")
            bot_text = fallback_text
            should_end = False
            degraded = True
            error_msg = str(e)

        # Persist bot reply
        try:
            storage.add_message(call_id, "bot", bot_text)
        except Exception as e:
            logger.error(f"Failed to persist bot reply: {e}")

        # Synthesize reply audio
        try:
            audio_b64, audio_mime = await tts_service.synthesize(bot_text, lang)
        except Exception as e:
            logger.error(f"Turn TTS failed: {e}")
            bot_text = fallback_text
            degraded = True
            try:
                audio_b64, audio_mime = await tts_service.synthesize(bot_text, lang)
            except Exception as e2:
                logger.error(f"Fallback TTS failed: {e2}")
                audio_b64, audio_mime = "", "audio/wav"

        return TurnResponse(
            bot_text=bot_text,
            bot_audio_base64=audio_b64,
            audio_mime=audio_mime,
            should_end=should_end,
            degraded=degraded,
            error=error_msg,
        )
    except Exception as e:
        logger.error(f"Unhandled error in call_turn: {e}")
        try:
            audio_b64, audio_mime = await tts_service.synthesize(fallback_text, lang)
        except Exception:
            audio_b64, audio_mime = "", "audio/wav"

        return TurnResponse(
            bot_text=fallback_text,
            bot_audio_base64=audio_b64,
            audio_mime=audio_mime,
            should_end=False,
            degraded=True,
            error=str(e),
        )


# ── POST /api/calls/{id}/end ──────────────────────────────────────────────────

@router.post("/{call_id}/end", response_model=EndCallResponse)
async def end_call(
    background_tasks: BackgroundTasks,
    call_id: str,
    recording: UploadFile = File(...),
    duration_seconds: float = Form(...),
):
    call = storage.get_call(call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found.")

    # Idempotency: if already processed, return cached result
    if call.get("status"):
        return EndCallResponse(
            call_id=call_id,
            summary=call.get("summary") or "",
            requirements=call.get("requirements") or [],
            objections=call.get("objections") or [],
            next_steps=call.get("next_steps") or [],
            status=call["status"],
            recording_url=call.get("recording_url") or "",
        )

    # Save recording
    rec_bytes = await recording.read()
    rec_mime = recording.content_type or "audio/webm"
    try:
        recording_url = storage.save_recording(call_id, rec_bytes, rec_mime)
    except Exception as e:
        logger.error(f"Recording save failed: {e}")
        recording_url = ""

    # Build transcript for summary
    messages = storage.get_messages(call_id)
    transcript = [{"role": m["role"], "text": m["text"]} for m in messages]

    # Generate summary (non-blocking with timeout)
    try:
        summary_data = await asyncio.wait_for(
            asyncio.to_thread(llm_service.generate_summary, transcript),
            timeout=8.0
        )
    except Exception as e:
        logger.warning(f"Summary generation failed or timed out ({e})")
        summary_data = {
            "summary": "Summary could not be generated.",
            "requirements": [],
            "objections": [],
            "next_steps": [],
            "status": "No Response",
        }

    # Persist
    storage.update_call_end(
        call_id,
        duration_seconds=duration_seconds,
        status=summary_data["status"],
        summary=summary_data["summary"],
        requirements=summary_data.get("requirements", []),
        objections=summary_data.get("objections", []),
        next_steps=summary_data.get("next_steps", []),
        recording_url=recording_url,
    )

    # Fire-and-forget n8n webhook
    if settings.n8n_webhook_url:
        background_tasks.add_task(
            _fire_n8n_webhook,
            {
                "call_id": call_id,
                "created_at": call.get("created_at", ""),
                "language": call.get("language", ""),
                "duration_seconds": duration_seconds,
                "status": summary_data["status"],
                "summary": summary_data["summary"],
                "requirements": summary_data.get("requirements", []),
                "objections": summary_data.get("objections", []),
                "next_steps": summary_data.get("next_steps", []),
                "recording_url": recording_url,
            },
        )

    return EndCallResponse(
        call_id=call_id,
        summary=summary_data["summary"],
        requirements=summary_data.get("requirements", []),
        objections=summary_data.get("objections", []),
        next_steps=summary_data.get("next_steps", []),
        status=summary_data["status"],
        recording_url=recording_url,
    )


async def _fire_n8n_webhook(payload: dict):
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(settings.n8n_webhook_url, json=payload)
            logger.info("n8n webhook fired successfully")
    except Exception as e:
        logger.warning(f"n8n webhook failed (non-fatal): {e}")


# ── GET /api/calls ────────────────────────────────────────────────────────────

@router.get("", response_model=list[CallListItem])
async def list_calls():
    rows = storage.list_calls()
    return [
        CallListItem(
            id=r["id"],
            created_at=_parse_dt(r["created_at"]),
            language=r["language"],
            duration_seconds=r.get("duration_seconds"),
            status=r.get("status"),
            summary=r.get("summary"),
        )
        for r in rows
    ]


# ── GET /api/calls/{id} ───────────────────────────────────────────────────────

@router.get("/{call_id}", response_model=CallDetail)
async def get_call(call_id: str):
    call = storage.get_call(call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found.")

    messages = storage.get_messages(call_id)
    transcript = [
        MessageItem(
            role=m["role"],
            text=m["text"],
            timestamp=_parse_dt(m["created_at"]),
        )
        for m in messages
    ]

    return CallDetail(
        id=call["id"],
        created_at=_parse_dt(call["created_at"]),
        language=call["language"],
        duration_seconds=call.get("duration_seconds"),
        status=call.get("status"),
        summary=call.get("summary"),
        requirements=call.get("requirements") or [],
        objections=call.get("objections") or [],
        next_steps=call.get("next_steps") or [],
        recording_url=call.get("recording_url"),
        transcript=transcript,
    )


# ── GET /api/recordings/{filename} ───────────────────────────────────────────

recording_router = APIRouter(prefix="/api/recordings", tags=["recordings"])


@recording_router.get("/{filename}")
async def serve_recording(filename: str):
    path = Path(settings.local_recordings_dir) / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Recording not found.")
    return FileResponse(str(path), media_type="audio/webm")


# ── Helper ────────────────────────────────────────────────────────────────────

def _parse_dt(value) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            pass
    return datetime.now(timezone.utc)
