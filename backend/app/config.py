"""Application configuration loaded from environment variables / .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
_ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    # backend/.env is found regardless of the directory uvicorn is started from.
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE, env_file_encoding="utf-8", extra="ignore", protected_namespaces=("settings_",)
    )

    app_name: str = "TeluguConnect API"
    app_env: Literal["development", "production"] = "development"
    log_level: str = "INFO"

    # Stored as a raw comma-separated string; use `cors_origin_list`.
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"
    cors_origin_regex: str = ""

    max_text_length: int = Field(default=2000, ge=1, le=10000)
    max_request_bytes: int = Field(default=16384, ge=1024, le=1_048_576)

    # --- Security & load (Phase 8) ---
    # Comma-separated SHA-256 hashes of access keys (scripts/make_access_key.py). Empty = open server.
    access_key_hashes: str = ""
    # Translations per caller per minute (0 = off). A person typing never gets near 60.
    rate_limit_per_minute: int = Field(default=60, ge=0, le=10_000)
    # Requests allowed to wait for the model (it runs one at a time). Beyond this: 503 busy.
    max_pending_translations: int = Field(default=6, ge=0, le=1000)

    translation_engine: Literal["mock", "indictrans2"] = "mock"
    transliteration_engine: Literal["mock", "indicxlit"] = "mock"

    # --- Model settings (Phase 2) ---
    # Secret: Hugging Face read token, needed because IndicTrans2 is gated. Server-side only.
    hf_token: str = ""
    model_cache_dir: str = str(BACKEND_DIR / "model_cache")
    indictrans2_model: str = "ai4bharat/indictrans2-en-indic-dist-200M"
    # Pinned commit: the model runs custom Python code from the repo (trust_remote_code).
    indictrans2_revision: str = "2cfd0a20057756d756bf3e53528f492afc52f91a"
    indictrans2_num_beams: int = Field(default=5, ge=1, le=10)
    indicxlit_dir: str = str(BACKEND_DIR / "model_cache" / "indicxlit-indic-en")
    indicxlit_beam: int = Field(default=4, ge=1, le=10)
    torch_num_threads: int = Field(default=0, ge=0, le=64)  # 0 = PyTorch default

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
