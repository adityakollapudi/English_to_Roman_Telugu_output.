from fastapi import APIRouter, Depends

from app.api.deps import get_pipeline
from app.api.schemas.translation import (
    EngineInfo,
    ErrorResponse,
    TranslateRequest,
    TranslateResponse,
    TransliterateRequest,
    TransliterateResponse,
)
from app.services.translation_service import TranslationPipeline

router = APIRouter(prefix="/api/v1", tags=["translation"])

_ERRORS = {
    401: {"model": ErrorResponse, "description": "Access key missing or invalid (only when the server uses keys)"},
    413: {"model": ErrorResponse, "description": "Request body too large"},
    422: {"model": ErrorResponse, "description": "Validation error"},
    501: {"model": ErrorResponse, "description": "Mock engine has no fixture for this input (Phase 1)"},
    429: {"model": ErrorResponse, "description": "Rate limit reached; see Retry-After"},
    503: {"model": ErrorResponse, "description": "Engine not ready, or busy (code 'busy', Retry-After: 5)"},
}


@router.post(
    "/translate",
    response_model=TranslateResponse,
    responses=_ERRORS,
    summary="Translate English to Telugu script and/or Roman Telugu",
)
def translate(
    body: TranslateRequest, pipeline: TranslationPipeline = Depends(get_pipeline)
) -> TranslateResponse:
    result = pipeline.translate(body.text, body.tone, body.output_format)
    return TranslateResponse(
        original=body.text,
        telugu=result.telugu,
        roman_telugu=result.roman_telugu,
        tone=body.tone,
        output_format=body.output_format,
        engine=EngineInfo(
            translation=pipeline.translator.name,
            transliteration=pipeline.transliterator.name if result.roman_telugu else None,
        ),
    )


@router.post(
    "/transliterate",
    response_model=TransliterateResponse,
    responses=_ERRORS,
    summary="Transliterate Telugu script to Roman Telugu",
)
def transliterate(
    body: TransliterateRequest, pipeline: TranslationPipeline = Depends(get_pipeline)
) -> TransliterateResponse:
    return TransliterateResponse(
        original=body.text,
        roman_telugu=pipeline.transliterate(body.text),
        engine=EngineInfo(transliteration=pipeline.transliterator.name),
    )
