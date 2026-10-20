"""
TTS service — provider abstraction.

TTS_PROVIDER=gemini  (default)  → Gemini TTS API
TTS_PROVIDER=edge               → edge-tts (offline, free)

Auto-fallback: on error, retries once then switches provider for that turn.
Returns (audio_bytes: bytes, mime_type: str).
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import time
from typing import Literal

from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# ── Voice maps ────────────────────────────────────────────────────────────────

# Gemini TTS voices (Chirp3 / Aria style voices)
GEMINI_VOICES: dict[str, str] = {
    "en": "Aoede",      # Clear, friendly English voice
    "hi": "Leda",       # Hindi voice
    "te": "Puck",       # Telugu / South Asian voice
}

# edge-tts voice names
EDGE_VOICES: dict[str, str] = {
    "en": "en-IN-NeerjaNeural",
    "hi": "hi-IN-SwaraNeural",
    "te": "te-IN-ShrutiNeural",
}


def _raw_pcm_to_wav(pcm_bytes: bytes, sample_rate: int = 24000) -> bytes:
    """Wrap raw 16-bit mono PCM bytes in a standard RIFF WAV header."""
    import io, wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


# ── Gemini TTS ────────────────────────────────────────────────────────────────

async def _gemini_tts(text: str, language: str) -> tuple[bytes, str]:
    voice_name = GEMINI_VOICES.get(language, GEMINI_VOICES["en"])

    if not settings.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is not set")

    # Use the newer client-based TTS
    try:
        from google import genai as genai_new
        client = genai_new.Client(api_key=settings.gemini_api_key)

        t0 = time.monotonic()
        response = client.models.generate_content(
            model=settings.gemini_tts_model,
            contents=text,
            config=genai_new.types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=genai_new.types.SpeechConfig(
                    voice_config=genai_new.types.VoiceConfig(
                        prebuilt_voice_config=genai_new.types.PrebuiltVoiceConfig(
                            voice_name=voice_name,
                        )
                    )
                ),
            ),
        )
        elapsed = time.monotonic() - t0
        logger.info(f"Gemini TTS ({voice_name}) completed in {elapsed:.2f}s")

        # Extract audio data
        audio_data = response.candidates[0].content.parts[0].inline_data.data
        raw_mime = response.candidates[0].content.parts[0].inline_data.mime_type or "audio/wav"

        if isinstance(audio_data, str):
            audio_bytes = base64.b64decode(audio_data)
        else:
            audio_bytes = audio_data

        # Convert raw PCM (audio/L16) to standard playable WAV with RIFF header
        if "l16" in raw_mime.lower() or "pcm" in raw_mime.lower() or not audio_bytes.startswith(b"RIFF"):
            sample_rate = 24000
            if "rate=" in raw_mime:
                try:
                    rate_str = raw_mime.split("rate=")[1].split(";")[0]
                    sample_rate = int(rate_str)
                except Exception:
                    sample_rate = 24000
            audio_bytes = _raw_pcm_to_wav(audio_bytes, sample_rate=sample_rate)
            mime = "audio/wav"
        else:
            mime = raw_mime

        return audio_bytes, mime

    except Exception as e:
        logger.error(f"Gemini TTS (new client) failed: {e}")
        raise


# ── edge-tts ─────────────────────────────────────────────────────────────────

async def _edge_tts(text: str, language: str) -> tuple[bytes, str]:
    """Use edge-tts to synthesise text; returns (mp3_bytes, 'audio/mpeg')."""
    import edge_tts  # type: ignore

    voice = EDGE_VOICES.get(language, EDGE_VOICES["en"])
    t0 = time.monotonic()

    communicate = edge_tts.Communicate(text=text, voice=voice)
    buf = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])

    elapsed = time.monotonic() - t0
    logger.info(f"edge-tts ({voice}) completed in {elapsed:.2f}s")

    buf.seek(0)
    return buf.read(), "audio/mpeg"


# ── Public API ────────────────────────────────────────────────────────────────

async def synthesize(text: str, language: str = "en") -> tuple[str, str]:
    """
    Synthesize text to speech.
    Returns (base64_audio_string, mime_type).
    Auto-falls-back between Gemini and edge-tts.
    """
    provider = settings.tts_provider.lower()

    primary = _gemini_tts if provider == "gemini" else _edge_tts
    fallback = _edge_tts if provider == "gemini" else _gemini_tts
    primary_name = provider
    fallback_name = "edge" if provider == "gemini" else "gemini"

    # Try primary
    for attempt in range(2):
        try:
            audio_bytes, mime = await asyncio.wait_for(primary(text, language), timeout=12.0)
            logger.info(f"TTS served by {primary_name}")
            return base64.b64encode(audio_bytes).decode(), mime
        except Exception as e:
            msg = str(e).lower()
            if "429" in msg or "quota" in msg or "resource_exhausted" in msg:
                if attempt == 0:
                    logger.warning(f"{primary_name} TTS rate-limited, retrying in 1s...")
                    await asyncio.sleep(1)
                    continue
            logger.warning(f"{primary_name} TTS failed ({e}), falling back to {fallback_name}")
            break

    # Fallback
    try:
        audio_bytes, mime = await asyncio.wait_for(fallback(text, language), timeout=8.0)
        logger.info(f"TTS served by {fallback_name} (fallback)")
        return base64.b64encode(audio_bytes).decode(), mime
    except Exception as e:
        logger.error(f"Both TTS providers failed: {e}")
        silent_wav = _silent_wav()
        return base64.b64encode(silent_wav).decode(), "audio/wav"


def _silent_wav(duration_ms: int = 500, sample_rate: int = 22050) -> bytes:
    """Generate a minimal silent WAV so the frontend doesn't break."""
    import struct
    num_samples = sample_rate * duration_ms // 1000
    data = b"\x00\x00" * num_samples
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + len(data), b"WAVE",
        b"fmt ", 16, 1, 1, sample_rate, sample_rate * 2, 2, 16,
        b"data", len(data),
    )
    return header + data
