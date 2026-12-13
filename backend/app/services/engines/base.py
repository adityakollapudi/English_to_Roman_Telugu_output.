"""Engine interfaces. Translation and transliteration stay separate services."""

from abc import ABC, abstractmethod
from typing import Literal

Tone = Literal["casual", "formal"]


class EngineError(Exception):
    """Base class for engine failures, mapped to HTTP errors by the API layer."""

    code = "engine_error"
    status_code = 500


class EngineUnavailableError(EngineError):
    """Model not loaded / failed to load."""

    code = "engine_unavailable"
    status_code = 503


class MockNoMatchError(EngineError):
    """The mock engine has no fixture for this input (Phase 1 only)."""

    code = "mock_no_match"
    status_code = 501


class TranslationEngine(ABC):
    name: str

    @abstractmethod
    def is_ready(self) -> bool: ...

    @abstractmethod
    def translate(self, text: str, tone: Tone) -> str:
        """English text -> Telugu script."""


class TransliterationEngine(ABC):
    name: str

    @abstractmethod
    def is_ready(self) -> bool: ...

    @abstractmethod
    def to_roman(self, telugu_text: str) -> str:
        """Telugu script -> Roman (Latin) Telugu."""
