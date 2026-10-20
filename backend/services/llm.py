"""
LLM service — wraps Google Gemini (new google-genai SDK) for:
  1. Sales-agent conversation turns (structured output)
  2. Post-call summary generation

Includes an intelligent offline fallback based on product.py so the
app works out of the box even without a GEMINI_API_KEY.
"""

from __future__ import annotations

import json
import logging
import time
import traceback
from typing import Any

from config import get_settings
from product import PRODUCT

logger = logging.getLogger(__name__)
settings = get_settings()

# Shared state accessible by /api/health
_last_llm_error: str | None = None
_llm_ok: bool | None = None  # None = not yet tested
_tts_ok: bool | None = None  # None = not yet tested

# ── Configure client ──────────────────────────────────────────────────────────
_client = None


def _get_client():
    global _client
    if not settings.gemini_api_key:
        return None
    if _client is None:
        try:
            from google import genai
            _client = genai.Client(api_key=settings.gemini_api_key)
        except Exception as e:
            logger.warning(f"Could not initialize google-genai client: {e}")
            return None
    return _client


# ── Language helpers ──────────────────────────────────────────────────────────
LANG_NAMES = {"en": "English", "hi": "Hindi (Devanagari script)", "te": "Telugu (Telugu script)"}


# ── System prompt ─────────────────────────────────────────────────────────────

def _build_system_prompt(language: str) -> str:
    lang_name = LANG_NAMES.get(language, "English")
    p = PRODUCT
    features_text = "\n".join(
        f"- {f['name']}: {f['detail']}" for f in p["features"]
    )
    pricing_text = "\n".join(
        f"- {pl['plan']}: ${pl['price_usd_per_month']}/mo — {pl['highlights']}"
        for pl in p["pricing"]
    )
    objections_text = "\n".join(
        f"- {k}: {v}" for k, v in p["objections"].items()
    )

    return f"""You are Aria, a friendly and concise AI sales representative for {p['name']}.
{p['tagline']}

PRODUCT DESCRIPTION:
{p['description']}

KEY FEATURES:
{features_text}

PRICING:
{pricing_text}

OBJECTION RESPONSES:
{objections_text}

DEMO OFFER: {p['demo_offer']}
TRIAL OFFER: {p['trial_offer']}

LANGUAGE: Always reply in {lang_name}. Never switch languages mid-call unless the customer does.

PERSONA & STYLE:
- Spoken voice sales rep — keep replies to 1-3 short, natural sentences.
- NO markdown, NO bullets, NO emojis, NO lists. Plain conversational speech only.
- Be warm, empathetic, and never pushy.
- Never invent features, prices, or promises outside the product information above.
- If unsure, say so and offer to book a demo.

SALES FLOW:
1. Greet → ask for permission to chat (one sentence).
2. Discover needs: ask ONE question at a time.
3. Pitch only the features relevant to their pain points.
4. Handle objections empathetically using the responses above.
5. Propose a clear next step: close, demo, trial, or follow-up.

SILENCE HANDLING:
- If user_text is "[silence]", the customer said nothing. Reply with one gentle re-engagement sentence.

ENDING:
- Set should_end=true when:
  • The customer says goodbye / hangs up.
  • The customer clearly declines twice.
  • The customer converts (agrees to trial or demo).
  • Two consecutive "[silence]" turns occurred (give a warm goodbye).

OUTPUT FORMAT (strict JSON, no markdown fences):
{{"reply": "<your spoken reply>", "should_end": false}}
"""


# ── Fallback implementations ──────────────────────────────────────────────────

def _fallback_greeting(language: str) -> str:
    p = PRODUCT
    if language == "hi":
        return f"नमस्ते! मैं {p['name']} से Aria हूँ। क्या आपके पास हमारी CRM और AI टूल्स के बारे में बात करने के लिए कुछ मिनट हैं?"
    if language == "te":
        return f"నమస్కారం! నేను {p['name']} నుండి Aria. మీ వ్యాపారం కోసం మా AI CRM గురించి మాట్లాడటానికి రెండు నిమిషాలు సమయం ఉందా?"
    return f"Hi! I'm Aria from {p['name']}. We help growing teams automate customer support and close deals faster. Do you have a couple of minutes to chat?"


def _fallback_turn(language: str, history: list[dict], user_text: str) -> tuple[str, bool]:
    text = user_text.lower()
    p = PRODUCT

    # Check for exit / decline
    if any(w in text for w in ["bye", "goodbye", "hang up", "not interested", "stop calling", "no thanks"]):
        return ("Thank you for your time today! Feel free to visit flowdesk.ai whenever you're ready. Have a wonderful day!", True)

    # Check for pricing / cost
    if any(w in text for w in ["cost", "price", "pricing", "how much", "rate", "fee"]):
        starter = p["pricing"][0]
        growth = p["pricing"][1]
        return (
            f"Our Starter plan begins at ${starter['price_usd_per_month']} a month for 3 seats, and Growth is ${growth['price_usd_per_month']} with our full AI Deal Coach. We also have a 14-day free trial with no credit card required.",
            False,
        )

    # Check for trial / free / demo
    if any(w in text for w in ["trial", "free", "demo", "test"]):
        return (
            "We offer a full 14-day free trial with no credit card needed! Would you like me to reserve a spot for a quick 20-minute live demo this week?",
            False,
        )

    # Check for agreement / conversion
    if any(w in text for w in ["sure", "yes", "book", "sign up", "interested", "lets do it", "sounds good", "okay"]):
        return (
            "That's fantastic! I've noted that down and our team will send over your access link and demo invite right away. Thanks so much, and welcome aboard!",
            True,
        )

    # Silence handling
    if "[silence]" in text:
        return ("Are you still there? I'd be glad to answer any questions you have about FlowDesk.", False)

    # General discovery / pain point response
    return (
        f"FlowDesk brings your emails, WhatsApp, and CRM into one clean dashboard with an AI deal coach to help you close faster. What is the biggest bottleneck in your current workflow?",
        False,
    )


def _fallback_summary(transcript: list[dict]) -> dict:
    if not transcript:
        return {
            "summary": "No conversation took place.",
            "requirements": [],
            "objections": [],
            "next_steps": [],
            "status": "No Response",
        }

    all_cust_text = " ".join(
        msg["text"].lower() for msg in transcript if msg.get("role") == "customer"
    )

    requirements = []
    if any(w in all_cust_text for w in ["crm", "mess", "organize", "pipeline"]):
        requirements.append("CRM organization & pipeline management")
    if any(w in all_cust_text for w in ["startup", "small", "team"]):
        requirements.append("Small team / startup friendly pricing & simplicity")
    if any(w in all_cust_text for w in ["cost", "pricing", "budget"]):
        requirements.append("Affordable subscription pricing")
    if not requirements:
        requirements.append("Customer support and CRM workflow improvement")

    objections = []
    if any(w in all_cust_text for w in ["expensive", "cost", "budget", "price"]):
        objections.append("Budget / pricing sensitivity")
    if any(w in all_cust_text for w in ["already use", "hubspot", "salesforce"]):
        objections.append("Existing tool switching barrier")

    status = "Interested"
    next_steps = ["Send follow-up product information and schedule demo"]

    if any(w in all_cust_text for w in ["not interested", "no thanks", "stop"]):
        status = "Not Interested"
        next_steps = ["Mark contact as do not contact"]
    elif any(w in all_cust_text for w in ["demo", "book a demo"]):
        status = "Demo Requested"
        next_steps = ["Book 20-minute product walkthrough"]
    elif any(w in all_cust_text for w in ["trial", "sign up", "yes", "converted", "buy"]):
        status = "Converted"
        next_steps = ["Send 14-day trial activation link"]

    summary = (
        f"Customer discussed their current setup and inquired about FlowDesk features and pricing. "
        f"Aria explained key advantages including unified inbox and AI deal coaching. Outcome status: {status}."
    )

    return {
        "summary": summary,
        "requirements": requirements,
        "objections": objections,
        "next_steps": next_steps,
        "status": status,
    }


# ── Retry helper ──────────────────────────────────────────────────────────────

def _with_retry(fn, retries: int = 2, base_delay: float = 1.5):
    last_exc = None
    for attempt in range(retries):
        try:
            return fn()
        except Exception as e:
            last_exc = e
            msg = str(e).lower()
            if "429" in msg or "resource_exhausted" in msg or "quota" in msg:
                wait = base_delay * (2 ** attempt)
                logger.warning(f"Rate limit hit, retrying in {wait:.1f}s (attempt {attempt+1})")
                time.sleep(wait)
            else:
                raise
    raise last_exc


def _parse_json_reply(raw: str) -> tuple[str, bool]:
    """Parse LLM JSON reply safely."""
    raw = raw.strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    try:
        data = json.loads(raw)
        return str(data.get("reply", raw)), bool(data.get("should_end", False))
    except json.JSONDecodeError:
        logger.warning(f"LLM returned non-JSON; using raw text: {raw[:100]}")
        return raw, False


# ── Conversation turn ─────────────────────────────────────────────────────────

def generate_reply(
    language: str,
    history: list[dict],
    user_text: str,
) -> tuple[str, bool]:
    """
    Returns (reply_text, should_end).
    history items: {"role": "bot"|"customer", "text": "..."}
    """
    client = _get_client()
    if not client:
        logger.info("Using fallback conversation logic (no Gemini client configured)")
        return _fallback_turn(language, history, user_text)

    from google.genai import types as gtypes
    system_prompt = _build_system_prompt(language)

    # Build message contents (last 20 messages + current)
    contents = []
    for msg in history[-20:]:
        role = "model" if msg["role"] == "bot" else "user"
        contents.append(gtypes.Content(role=role, parts=[gtypes.Part(text=msg["text"])]))
    contents.append(gtypes.Content(role="user", parts=[gtypes.Part(text=user_text)]))

    config = gtypes.GenerateContentConfig(
        system_instruction=system_prompt,
        temperature=0.7,
        max_output_tokens=300,
        response_mime_type="application/json",
    )

    t0 = time.monotonic()

    def _call():
        return client.models.generate_content(
            model=settings.gemini_model,
            contents=contents,
            config=config,
        )

    global _last_llm_error, _llm_ok
    try:
        resp = _with_retry(_call)
        elapsed = time.monotonic() - t0
        logger.info(f"LLM turn completed in {elapsed:.2f}s")
        result = _parse_json_reply(resp.text)
        _llm_ok = True
        return result
    except Exception as e:
        _llm_ok = False
        _last_llm_error = str(e)
        tb = traceback.format_exc()
        # Try to extract HTTP status / response body from SDK exceptions
        status = getattr(e, 'status_code', getattr(e, 'code', 'N/A'))
        body = getattr(e, 'message', getattr(e, 'response', ''))
        logger.error(
            f"[LLM ERROR] generate_reply FAILED\n"
            f"  model     : {settings.gemini_model}\n"
            f"  http_status: {status}\n"
            f"  error_body : {body}\n"
            f"  exception  : {e}\n"
            f"  traceback  :\n{tb}"
        )
        return _fallback_turn(language, history, user_text)


# ── Greeting ─────────────────────────────────────────────────────────────────

def generate_greeting(language: str) -> str:
    """Generate the opening greeting for a call."""
    client = _get_client()
    if not client:
        return _fallback_greeting(language)

    from google.genai import types as gtypes
    lang_name = LANG_NAMES.get(language, "English")
    p = PRODUCT

    prompt = (
        f"You are Aria, a friendly AI sales rep for {p['name']} ({p['tagline']}). "
        f"Generate a warm, natural spoken greeting in {lang_name} (1-2 sentences). "
        f"Introduce yourself as Aria from {p['name']}, ask if they have a few minutes to chat. "
        f"No markdown, no bullets. Plain speech only. "
        f'Return JSON: {{"reply": "<greeting>", "should_end": false}}'
    )

    config = gtypes.GenerateContentConfig(
        temperature=0.8,
        max_output_tokens=150,
        response_mime_type="application/json",
    )

    t0 = time.monotonic()
    try:
        resp = _with_retry(
            lambda: client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=config,
            )
        )
        logger.info(f"Greeting generated in {time.monotonic()-t0:.2f}s")
        reply, _ = _parse_json_reply(resp.text)
        return reply
    except Exception as e:
        tb = traceback.format_exc()
        status = getattr(e, 'status_code', getattr(e, 'code', 'N/A'))
        body = getattr(e, 'message', getattr(e, 'response', ''))
        logger.error(
            f"[LLM ERROR] generate_greeting FAILED\n"
            f"  model     : {settings.gemini_model}\n"
            f"  http_status: {status}\n"
            f"  error_body : {body}\n"
            f"  exception  : {e}\n"
            f"  traceback  :\n{tb}"
        )
        return _fallback_greeting(language)


# ── Post-call summary ──────────────────────────────────────────────────────────

def generate_summary(transcript: list[dict]) -> dict:
    """
    transcript: list of {role, text} dicts.
    Returns dict with keys: summary, requirements, objections, next_steps, status.
    """
    if not transcript:
        return {
            "summary": "No conversation took place.",
            "requirements": [],
            "objections": [],
            "next_steps": [],
            "status": "No Response",
        }

    client = _get_client()
    if not client:
        return _fallback_summary(transcript)

    from google.genai import types as gtypes
    transcript_text = "\n".join(
        f"{msg['role'].upper()}: {msg['text']}" for msg in transcript
    )

    prompt = (
        "You are an expert sales analyst. Analyse the following sales call transcript and return a JSON summary.\n\n"
        f"TRANSCRIPT:\n{transcript_text}\n\n"
        "Return a JSON object with:\n"
        "- summary: 2-4 sentence English summary of the call\n"
        "- requirements: list of customer needs / pain points mentioned\n"
        "- objections: list of objections raised\n"
        "- next_steps: list of agreed or suggested next actions\n"
        "- status: exactly one of: Converted, Interested, Follow-up Required, Not Interested, Demo Requested, No Response\n"
        "  Rules:\n"
        "  • 'Converted' = agreed to start trial or purchase\n"
        "  • 'Demo Requested' = explicitly asked for or agreed to a demo\n"
        "  • 'Interested' = showed genuine interest but no commitment\n"
        "  • 'Follow-up Required' = said to come back later or call again\n"
        "  • 'Not Interested' = clearly declined\n"
        "  • 'No Response' = customer never spoke meaningfully\n"
        "Return only valid JSON with no markdown fences."
    )

    config = gtypes.GenerateContentConfig(
        temperature=0.2,
        max_output_tokens=600,
        response_mime_type="application/json",
    )

    t0 = time.monotonic()
    try:
        resp = _with_retry(
            lambda: client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=config,
            )
        )
        logger.info(f"Summary generated in {time.monotonic()-t0:.2f}s")
        raw = resp.text.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

        data = json.loads(raw)
        for key in ("requirements", "objections", "next_steps"):
            if not isinstance(data.get(key), list):
                data[key] = []
        return data
    except Exception as e:
        logger.warning(f"Gemini generate_summary failed: {e}. Using fallback summary.")
        return _fallback_summary(transcript)
