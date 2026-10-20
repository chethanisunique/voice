#!/usr/bin/env python3
"""
Smoke test for VoiceCloser backend (Phase 1 checkpoint).
Runs: health → product → start call → 2 turns → end call → get call.

Usage:
    python test_smoke.py [--base-url http://localhost:8000]

Requires:
    pip install httpx
    The backend must be running: cd backend && python main.py
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

parser = argparse.ArgumentParser()
parser.add_argument("--base-url", default="http://localhost:8000")
args = parser.parse_args()
BASE = args.base_url.rstrip("/")

client = httpx.Client(timeout=60)

PASS = "\033[92mPASS\033[0m"
FAIL = "\033[91mFAIL\033[0m"


def check(name: str, cond: bool, detail: str = ""):
    if cond:
        print(f"  {PASS} {name}")
    else:
        print(f"  {FAIL} {name}  <- {detail}")
        sys.exit(1)


print(f"\n{'='*55}")
print("  VoiceCloser Backend Smoke Test")
print(f"  Target: {BASE}")
print(f"{'='*55}\n")

# ── 1. Health ─────────────────────────────────────────────────────────────────
print("1. GET /api/health")
r = client.get(f"{BASE}/api/health")
check("status 200", r.status_code == 200, r.text)
data = r.json()
check("status=ok", data.get("status") == "ok", str(data))
check("storage key present", "storage" in data)
check("tts_provider key present", "tts_provider" in data)

# ── 2. Product ────────────────────────────────────────────────────────────────
print("\n2. GET /api/product")
r = client.get(f"{BASE}/api/product")
check("status 200", r.status_code == 200, r.text)
data = r.json()
check("name present", bool(data.get("name")), str(data))
check("tagline present", bool(data.get("tagline")))
check("description present", bool(data.get("description")))

# ── 3. Start call ─────────────────────────────────────────────────────────────
print("\n3. POST /api/calls/start")
r = client.post(
    f"{BASE}/api/calls/start",
    json={"language": "en", "consent": True},
)
check("status 200", r.status_code == 200, r.text)
start_data = r.json()
call_id = start_data.get("call_id")
check("call_id present", bool(call_id), str(start_data))
check("greeting_text present", bool(start_data.get("greeting_text")))
check("greeting_audio_base64 present", bool(start_data.get("greeting_audio_base64")))
check("audio_mime present", bool(start_data.get("audio_mime")))
print(f"  call_id = {call_id}")
print(f"  greeting = {start_data['greeting_text'][:80]}...")

# ── 4. Reject start without consent ──────────────────────────────────────────
print("\n4. POST /api/calls/start (no consent -> 400)")
r = client.post(
    f"{BASE}/api/calls/start",
    json={"language": "en", "consent": False},
)
check("status 400", r.status_code == 400, r.text)

# ── 5. Turn 1 ─────────────────────────────────────────────────────────────────
print("\n5. POST /api/calls/{id}/turn  (turn 1)")
r = client.post(
    f"{BASE}/api/calls/{call_id}/turn",
    json={"user_text": "Hi Aria, yes I have a minute. We're a small 5-person startup and our CRM is a mess."},
)
check("status 200", r.status_code == 200, r.text)
turn1 = r.json()
check("bot_text present", bool(turn1.get("bot_text")))
check("bot_audio_base64 present", bool(turn1.get("bot_audio_base64")))
check("should_end is bool", isinstance(turn1.get("should_end"), bool))
print(f"  bot = {turn1['bot_text'][:80]}...")

# ── 6. Turn 2 ─────────────────────────────────────────────────────────────────
print("\n6. POST /api/calls/{id}/turn  (turn 2)")
r = client.post(
    f"{BASE}/api/calls/{call_id}/turn",
    json={"user_text": "What does FlowDesk cost? Is there a free trial?"},
)
check("status 200", r.status_code == 200, r.text)
turn2 = r.json()
check("bot_text present", bool(turn2.get("bot_text")))
print(f"  bot = {turn2['bot_text'][:80]}...")

# ── 7. End call ───────────────────────────────────────────────────────────────
print("\n7. POST /api/calls/{id}/end")
# Fake 5-second webm blob (silent — just for API contract test)
fake_webm = b"\x1aE\xdf\xa3" + b"\x00" * 200  # minimal EBML header bytes

r = client.post(
    f"{BASE}/api/calls/{call_id}/end",
    files={"recording": ("call.webm", fake_webm, "audio/webm")},
    data={"duration_seconds": "35.5"},
)
check("status 200", r.status_code == 200, r.text)
end_data = r.json()
check("call_id matches", end_data.get("call_id") == call_id)
check("summary present", bool(end_data.get("summary")))
check("status valid", end_data.get("status") in [
    "Converted", "Interested", "Follow-up Required",
    "Not Interested", "Demo Requested", "No Response",
], end_data.get("status"))
check("requirements is list", isinstance(end_data.get("requirements"), list))
check("objections is list", isinstance(end_data.get("objections"), list))
check("next_steps is list", isinstance(end_data.get("next_steps"), list))
print(f"  status = {end_data['status']}")
print(f"  summary = {end_data['summary'][:100]}...")

# ── 8. Idempotency ────────────────────────────────────────────────────────────
print("\n8. POST /api/calls/{id}/end  (idempotency -- second call)")
r2 = client.post(
    f"{BASE}/api/calls/{call_id}/end",
    files={"recording": ("call.webm", fake_webm, "audio/webm")},
    data={"duration_seconds": "35.5"},
)
check("status 200 (idempotent)", r2.status_code == 200, r2.text)
check("same status", r2.json().get("status") == end_data["status"])

# ── 9. Get call list ──────────────────────────────────────────────────────────
print("\n9. GET /api/calls")
r = client.get(f"{BASE}/api/calls")
check("status 200", r.status_code == 200, r.text)
calls = r.json()
check("returns list", isinstance(calls, list))
check("our call in list", any(c["id"] == call_id for c in calls))

# ── 10. Get call detail ───────────────────────────────────────────────────────
print("\n10. GET /api/calls/{id}")
r = client.get(f"{BASE}/api/calls/{call_id}")
check("status 200", r.status_code == 200, r.text)
detail = r.json()
check("id matches", detail.get("id") == call_id)
check("transcript is list", isinstance(detail.get("transcript"), list))
check("transcript has messages", len(detail["transcript"]) >= 3, str(len(detail.get("transcript", []))))
check("all roles valid", all(m["role"] in ("bot", "customer") for m in detail["transcript"]))
print(f"  transcript messages: {len(detail['transcript'])}")

print(f"\n{'='*55}")
print("  ALL CHECKS PASSED -- Phase 1 complete!")
print(f"{'='*55}\n")
