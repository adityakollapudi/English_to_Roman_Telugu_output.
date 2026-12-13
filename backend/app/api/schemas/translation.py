"""Request/response models – the API contract shared by all clients."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import get_settings
from app.services.text_utils import contains_telugu, has_meaningful_content, normalize_text

Tone = Literal["casual", "formal"]
OutputFormat = Literal["telugu", "roman", "both"]


def _validate_text(value: str) -> str:
    value = normalize_text(value)
    if not value:
        raise ValueError("text must not be empty")
    max_len = get_settings().max_text_length
    if len(value) > max_len:
        raise ValueError(f"text must be at most {max_len} characters")
    if not has_meaningful_content(value):
        raise ValueError("text must contain at least one letter or digit")
    return value


class EngineInfo(BaseModel):
    translation: str | None = None
    transliteration: str | None = None


class TranslateRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "text": "Where are you going?",
                    "target_language": "te",
                    "output_format": "both",
                    "tone": "casual",
                }
            ]
        },
    )

    text: str = Field(..., description="English text explicitly submitted by the user.")
    target_language: Literal["te"] = "te"
    output_format: OutputFormat = "both"
    tone: Tone = "casual"

    @field_validator("text")
    @classmethod
    def _check(cls, value: str) -> str:
        return _validate_text(value)


class TranslateResponse(BaseModel):
    original: str
    telugu: str | None = Field(None, description="Null when output_format is 'roman'.")
    roman_telugu: str | None = Field(None, description="Null when output_format is 'telugu'.")
    tone: Tone
    output_format: OutputFormat
    engine: EngineInfo


class TransliterateRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"text": "నువ్వు ఎక్కడికి వెళ్తున్నావు?", "source_language": "te"}]},
    )

    text: str = Field(..., description="Telugu-script text.")
    source_language: Literal["te"] = "te"

    @field_validator("text")
    @classmethod
    def _check(cls, value: str) -> str:
        value = _validate_text(value)
        if not contains_telugu(value):
            raise ValueError("text must contain Telugu script characters")
        return value


class TransliterateResponse(BaseModel):
    original: str
    roman_telugu: str
    engine: EngineInfo


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
