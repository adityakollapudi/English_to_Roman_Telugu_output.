from fastapi import Request

from app.config import Settings, get_settings
from app.services.translation_service import TranslationPipeline


def get_pipeline(request: Request) -> TranslationPipeline:
    return request.app.state.pipeline


def get_app_settings(request: Request) -> Settings:
    """The settings this app was created with (tests create apps with their own)."""
    return getattr(request.app.state, "settings", None) or get_settings()
