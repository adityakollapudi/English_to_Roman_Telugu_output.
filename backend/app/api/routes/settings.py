from fastapi import APIRouter, Depends

from app.api.deps import get_app_settings, get_pipeline
from app.api.schemas.system import Defaults, Features, Limits, SettingsResponse
from app.config import Settings
from app.services.engines.mock import MockTranslationEngine
from app.services.translation_service import TranslationPipeline

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get(
    "/settings",
    response_model=SettingsResponse,
    response_model_exclude_none=True,
    summary="Server capabilities and defaults for clients",
)
def get_server_settings(
    pipeline: TranslationPipeline = Depends(get_pipeline), s: Settings = Depends(get_app_settings)
) -> SettingsResponse:
    translator = pipeline.translator
    return SettingsResponse(
        api_version="v1",
        supported_target_languages=["te"],
        output_formats=["telugu", "roman", "both"],
        tones=["casual", "formal"],
        defaults=Defaults(target_language="te", output_format="both", tone="casual"),
        limits=Limits(max_text_length=s.max_text_length, max_request_bytes=s.max_request_bytes),
        features=Features(history=False),
        engines={"translation": translator.name, "transliteration": pipeline.transliterator.name},
        mock_examples=translator.examples() if isinstance(translator, MockTranslationEngine) else None,
    )
