"""Translation pipeline: English -> Telugu (IndicTrans2) -> Roman (IndicXlit)."""

from dataclasses import dataclass
from typing import Literal

from app.config import Settings

from .engines.base import Tone, TranslationEngine, TransliterationEngine
from .engines.mock import MockTranslationEngine, MockTransliterationEngine

OutputFormat = Literal["telugu", "roman", "both"]


@dataclass(frozen=True)
class PipelineResult:
    telugu: str | None
    roman_telugu: str | None


class TranslationPipeline:
    def __init__(
        self, translator: TranslationEngine, transliterator: TransliterationEngine
    ) -> None:
        self.translator = translator
        self.transliterator = transliterator

    def translate(self, text: str, tone: Tone, output_format: OutputFormat) -> PipelineResult:
        # Roman output is derived from the Telugu script, so we always translate first.
        telugu = self.translator.translate(text, tone)
        roman = self.transliterator.to_roman(telugu) if output_format in ("roman", "both") else None
        return PipelineResult(
            telugu=telugu if output_format in ("telugu", "both") else None,
            roman_telugu=roman,
        )

    def transliterate(self, telugu_text: str) -> str:
        return self.transliterator.to_roman(telugu_text)


def build_pipeline(settings: Settings) -> TranslationPipeline:
    """Create and load the engines selected by configuration.

    Real engines are imported lazily so the mock setup (and the test-suite) does not
    need PyTorch installed.
    """
    if settings.translation_engine == "indictrans2":
        from .indictrans import IndicTrans2Engine

        translator: TranslationEngine = IndicTrans2Engine(settings)
        translator.load()
    else:
        translator = MockTranslationEngine()

    if settings.transliteration_engine == "indicxlit":
        from .transliteration import IndicXlitEngine

        transliterator: TransliterationEngine = IndicXlitEngine(settings)
        transliterator.load()
    else:
        transliterator = MockTransliterationEngine()

    return TranslationPipeline(translator, transliterator)
