"""
Central configuration — reads from environment variables / .env file.
Loads .env using an absolute path to the backend directory.
"""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Gemini LLM ──────────────────────────────────────────────────────────
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # ── Gemini TTS ───────────────────────────────────────────────────────────
    gemini_tts_model: str = "gemini-2.5-flash-preview-tts"

    # ── TTS provider: "gemini" | "edge" ─────────────────────────────────────
    tts_provider: str = "gemini"

    # ── Supabase (optional) ──────────────────────────────────────────────────
    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_bucket: str = "recordings"

    # ── Local fallback paths ─────────────────────────────────────────────────
    local_db_path: str = "voicecloser.db"
    local_recordings_dir: str = "./recordings"

    # ── n8n (optional) ───────────────────────────────────────────────────────
    n8n_webhook_url: str = ""

    # ── Server ───────────────────────────────────────────────────────────────
    host: str = "0.0.0.0"
    port: int = 8000
    frontend_dist: str = "../frontend/dist"

    # ── CORS origins (comma-separated) ──────────────────────────────────────
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    @property
    def use_supabase(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key)

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
