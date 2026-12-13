from typing import Literal

from pydantic import BaseModel


class EngineStatus(BaseModel):
    name: str
    ready: bool
    # Load failure reason; only exposed when APP_ENV=development.
    error: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    environment: str
    engines: dict[str, EngineStatus]
    # True when /api/v1/* needs "Authorization: Bearer <access key>" (Phase 8).
    auth_required: bool = False


class Defaults(BaseModel):
    target_language: str
    output_format: str
    tone: str


class Limits(BaseModel):
    max_text_length: int
    max_request_bytes: int


class Features(BaseModel):
    history: bool


class SettingsResponse(BaseModel):
    api_version: str
    supported_target_languages: list[str]
    output_formats: list[str]
    tones: list[str]
    defaults: Defaults
    limits: Limits
    features: Features
    engines: dict[str, str]
    mock_examples: list[str] | None = None
