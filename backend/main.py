"""
FastAPI application entry point.
In production, also serves the built Vite frontend from ../frontend/dist.
"""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from config import get_settings
from models import HealthResponse, ProductResponse
from product import PRODUCT
from routes.calls import recording_router, router as calls_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)
settings = get_settings()

# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="VoiceCloser API",
    version="1.0.0",
    description="AI voice sales bot backend",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# ── CORS (dev only — in prod, same origin) ────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API routes ────────────────────────────────────────────────────────────────

app.include_router(calls_router)
app.include_router(recording_router)


# ── Startup validation ────────────────────────────────────────────────────────

@app.on_event("startup")
async def _startup_checks():
    """Log config and run one real probe each for LLM and TTS."""
    import services.llm as llm_service

    # ── 1. Config banner ──────────────────────────────────────────────────────
    api_key_loaded = bool(settings.gemini_api_key)
    logger.info("=" * 60)
    logger.info("STARTUP CONFIG")
    logger.info(f"  GEMINI_API_KEY loaded : {api_key_loaded}")
    logger.info(f"  GEMINI_MODEL          : {settings.gemini_model}")
    logger.info(f"  GEMINI_TTS_MODEL      : {settings.gemini_tts_model}")
    logger.info(f"  TTS_PROVIDER          : {settings.tts_provider}")
    logger.info(f"  STORAGE               : {'supabase' if settings.use_supabase else 'sqlite'}")
    logger.info("=" * 60)

    if not api_key_loaded:
        logger.warning("⚠️  No GEMINI_API_KEY — LLM and Gemini TTS will use fallbacks")
        llm_service._llm_ok = False
        llm_service._tts_ok = False
        llm_service._last_llm_error = "GEMINI_API_KEY not set"
        return

    # ── 2. LLM probe ─────────────────────────────────────────────────────────
    try:
        from google import genai
        from google.genai import types as gtypes
        client = genai.Client(api_key=settings.gemini_api_key)
        resp = await asyncio.wait_for(
            asyncio.to_thread(
                client.models.generate_content,
                model=settings.gemini_model,
                contents="Reply with the single word: OK",
                config=gtypes.GenerateContentConfig(max_output_tokens=5),
            ),
            timeout=15.0,
        )
        llm_service._llm_ok = True
        llm_service._last_llm_error = None
        logger.info(f"✅ LLM PROBE PASS — model={settings.gemini_model} reply={repr(resp.text)}")
    except Exception as e:
        llm_service._llm_ok = False
        llm_service._last_llm_error = str(e)
        status = getattr(e, 'status_code', getattr(e, 'code', 'N/A'))
        body   = getattr(e, 'message',     getattr(e, 'response', ''))
        logger.error(
            f"❌ LLM PROBE FAIL\n"
            f"  model      : {settings.gemini_model}\n"
            f"  http_status: {status}\n"
            f"  error      : {e}\n"
            f"  body       : {body}\n"
            f"  → If 404/NOT_FOUND, the model name is wrong. Try: gemini-2.0-flash or gemini-2.0-flash-lite\n"
            f"  → If 401/API_KEY_INVALID, check GEMINI_API_KEY in backend/.env\n"
            f"  → If 429/RESOURCE_EXHAUSTED, you are over quota on this key"
        )

    # ── 3. TTS probe ─────────────────────────────────────────────────────────
    try:
        from services import tts as tts_service
        b64, mime = await asyncio.wait_for(
            tts_service.synthesize("Test", "en"),
            timeout=20.0,
        )
        tts_ok = bool(b64)
        llm_service._tts_ok = tts_ok
        if tts_ok:
            logger.info(f"✅ TTS PROBE PASS — provider={settings.tts_provider} mime={mime} bytes={len(b64)}")
        else:
            logger.warning("⚠️  TTS PROBE WARN — returned empty audio")
    except Exception as e:
        llm_service._tts_ok = False
        logger.error(f"❌ TTS PROBE FAIL — {e}")

    logger.info("=" * 60)


# ── Health endpoint ───────────────────────────────────────────────────────────

@app.get("/api/health", response_model=HealthResponse, tags=["meta"])
async def health():
    import services.llm as llm_service
    return HealthResponse(
        status="ok",
        storage="supabase" if settings.use_supabase else "sqlite",
        tts_provider=settings.tts_provider,
        llm_ok=bool(llm_service._llm_ok),
        tts_ok=bool(llm_service._tts_ok),
        model=settings.gemini_model,
        last_llm_error=llm_service._last_llm_error,
    )


@app.get("/api/product", response_model=ProductResponse, tags=["meta"])
async def get_product():
    return ProductResponse(
        name=PRODUCT["name"],
        tagline=PRODUCT["tagline"],
        description=PRODUCT["description"],
    )


# ── Serve built frontend (production) ─────────────────────────────────────────

_dist = Path(__file__).parent / settings.frontend_dist

if _dist.exists():
    logger.info(f"Serving frontend from {_dist}")
    # Mount static assets (JS, CSS, images)
    _assets = _dist / "assets"
    if _assets.exists():
        app.mount("/assets", StaticFiles(directory=str(_assets)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        # Let /api/* pass through (already handled above)
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        index = _dist / "index.html"
        if index.exists():
            return FileResponse(str(index))
        return JSONResponse({"detail": "Frontend not built"}, status_code=404)
else:
    logger.info("Frontend dist not found — running in API-only / dev mode")


# ── Dev entrypoint ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
        log_level="info",
    )
