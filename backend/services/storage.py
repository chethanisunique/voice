"""
Storage service — Supabase when env vars are set, otherwise local SQLite + local files.
Public API is identical regardless of backend.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import get_settings

settings = get_settings()


# ────────────────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────────────────

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_or_none(v: Any) -> Any:
    """Parse a JSON string if it came back as a string."""
    if isinstance(v, str):
        try:
            return json.loads(v)
        except Exception:
            return v
    return v


# ────────────────────────────────────────────────────────────────────────────
# SQLite backend (development / no-Supabase fallback)
# ────────────────────────────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    language TEXT NOT NULL,
    consent_given INTEGER NOT NULL DEFAULT 0,
    consent_at TEXT,
    duration_seconds REAL,
    status TEXT,
    summary TEXT,
    requirements TEXT,
    objections TEXT,
    next_steps TEXT,
    recording_url TEXT
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    call_id TEXT NOT NULL REFERENCES calls(id),
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _get_sqlite() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.local_db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    conn.commit()
    return conn


_sqlite_conn: sqlite3.Connection | None = None


def _db() -> sqlite3.Connection:
    global _sqlite_conn
    if _sqlite_conn is None:
        _sqlite_conn = _get_sqlite()
    return _sqlite_conn


# ────────────────────────────────────────────────────────────────────────────
# Supabase backend
# ────────────────────────────────────────────────────────────────────────────

_supabase_client = None


def _supa():
    global _supabase_client
    if _supabase_client is None:
        from supabase import create_client
        _supabase_client = create_client(
            settings.supabase_url, settings.supabase_service_key
        )
    return _supabase_client


# ────────────────────────────────────────────────────────────────────────────
# Public API
# ────────────────────────────────────────────────────────────────────────────

def create_call(call_id: str, language: str) -> dict:
    now = _now()
    if settings.use_supabase:
        data = {
            "id": call_id,
            "created_at": now,
            "language": language,
            "consent_given": True,
            "consent_at": now,
        }
        _supa().table("calls").insert(data).execute()
        return data
    else:
        _db().execute(
            """
            INSERT INTO calls (id, created_at, language, consent_given, consent_at)
            VALUES (?, ?, ?, 1, ?)
            """,
            (call_id, now, language, now),
        )
        _db().commit()
        return {"id": call_id, "created_at": now, "language": language}


def add_message(call_id: str, role: str, text: str) -> str:
    msg_id = str(uuid.uuid4())
    now = _now()
    if settings.use_supabase:
        _supa().table("messages").insert(
            {"id": msg_id, "call_id": call_id, "role": role, "text": text, "created_at": now}
        ).execute()
    else:
        _db().execute(
            "INSERT INTO messages (id, call_id, role, text, created_at) VALUES (?,?,?,?,?)",
            (msg_id, call_id, role, text, now),
        )
        _db().commit()
    return msg_id


def get_messages(call_id: str) -> list[dict]:
    if settings.use_supabase:
        resp = (
            _supa()
            .table("messages")
            .select("*")
            .eq("call_id", call_id)
            .order("created_at")
            .execute()
        )
        return resp.data or []
    else:
        rows = _db().execute(
            "SELECT * FROM messages WHERE call_id=? ORDER BY created_at", (call_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def update_call_end(
    call_id: str,
    *,
    duration_seconds: float,
    status: str,
    summary: str,
    requirements: list[str],
    objections: list[str],
    next_steps: list[str],
    recording_url: str,
) -> None:
    if settings.use_supabase:
        _supa().table("calls").update(
            {
                "duration_seconds": duration_seconds,
                "status": status,
                "summary": summary,
                "requirements": requirements,
                "objections": objections,
                "next_steps": next_steps,
                "recording_url": recording_url,
            }
        ).eq("id", call_id).execute()
    else:
        _db().execute(
            """
            UPDATE calls SET
                duration_seconds=?, status=?, summary=?,
                requirements=?, objections=?, next_steps=?,
                recording_url=?
            WHERE id=?
            """,
            (
                duration_seconds,
                status,
                summary,
                json.dumps(requirements),
                json.dumps(objections),
                json.dumps(next_steps),
                recording_url,
                call_id,
            ),
        )
        _db().commit()


def get_call(call_id: str) -> dict | None:
    if settings.use_supabase:
        resp = _supa().table("calls").select("*").eq("id", call_id).single().execute()
        return resp.data
    else:
        row = _db().execute("SELECT * FROM calls WHERE id=?", (call_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        for key in ("requirements", "objections", "next_steps"):
            d[key] = _json_or_none(d.get(key))
        return d


def list_calls() -> list[dict]:
    if settings.use_supabase:
        resp = (
            _supa()
            .table("calls")
            .select("id,created_at,language,duration_seconds,status,summary")
            .order("created_at", desc=True)
            .execute()
        )
        return resp.data or []
    else:
        rows = _db().execute(
            "SELECT id,created_at,language,duration_seconds,status,summary FROM calls ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]


# ── Recording storage ────────────────────────────────────────────────────────

def save_recording(call_id: str, data: bytes, mime_type: str = "audio/webm") -> str:
    """Save recording bytes; return a public (or local) URL."""
    ext = "webm" if "webm" in mime_type else "bin"
    filename = f"{call_id}.{ext}"

    if settings.use_supabase:
        _supa().storage.from_(settings.supabase_bucket).upload(
            filename,
            data,
            {"content-type": mime_type},
        )
        url = _supa().storage.from_(settings.supabase_bucket).get_public_url(filename)
        return url
    else:
        rec_dir = Path(settings.local_recordings_dir)
        rec_dir.mkdir(parents=True, exist_ok=True)
        path = rec_dir / filename
        path.write_bytes(data)
        # Return a relative URL served by FastAPI
        return f"/api/recordings/{filename}"
