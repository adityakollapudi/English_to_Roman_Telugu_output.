"""Mock engines for Phase 1.

They only answer for a small fixed phrase table (mock_data.json) so that the API
contract and all clients can be built and tested before the real models exist.
They never fabricate output: unknown input raises MockNoMatchError (HTTP 501).
"""

import json
from pathlib import Path

from .base import MockNoMatchError, Tone, TranslationEngine, TransliterationEngine

_DATA_FILE = Path(__file__).with_name("mock_data.json")


def _load() -> dict:
    with _DATA_FILE.open(encoding="utf-8") as f:
        return json.load(f)


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


class MockTranslationEngine(TranslationEngine):
    name = "mock"

    def __init__(self) -> None:
        self._table: dict[str, dict[str, str]] = {
            _key(k): v for k, v in _load()["translations"].items()
        }

    def is_ready(self) -> bool:
        return True

    def translate(self, text: str, tone: Tone) -> str:
        entry = self._table.get(_key(text))
        if entry is None:
            raise MockNoMatchError(
                "The Phase 1 mock engine only knows a few fixed phrases "
                "(see GET /api/v1/settings -> mock_examples). "
                "Real translation arrives in Phase 2 (IndicTrans2)."
            )
        return entry[tone]

    def examples(self) -> list[str]:
        return list(_load()["translations"].keys())


class MockTransliterationEngine(TransliterationEngine):
    name = "mock"

    def __init__(self) -> None:
        self._table: dict[str, str] = {
            " ".join(k.split()): v for k, v in _load()["transliterations"].items()
        }

    def is_ready(self) -> bool:
        return True

    def to_roman(self, telugu_text: str) -> str:
        result = self._table.get(" ".join(telugu_text.split()))
        if result is None:
            raise MockNoMatchError(
                "The Phase 1 mock transliterator only knows the Telugu outputs of "
                "the mock translator. Real transliteration arrives in Phase 2 (IndicXlit)."
            )
        return result
