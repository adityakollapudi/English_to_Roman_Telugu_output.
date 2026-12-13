"""Real-model tests (slow; need models downloaded). Opt-in:

    $env:RUN_MODEL_TESTS="1"; pytest tests/test_models_integration.py -v -s

They check behaviour (script, structure, punctuation, numbers, latency), not exact
wording: translation quality is judged by native speakers in Phase 3.
"""

import os
import re
import time

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_MODEL_TESTS") != "1", reason="set RUN_MODEL_TESTS=1")

TELUGU = re.compile(r"[ఀ-౿]")


def _settings():
    from app.config import Settings

    return Settings(translation_engine="indictrans2", transliteration_engine="indicxlit")


@pytest.fixture(scope="module")
def xlit():
    from app.services.transliteration import IndicXlitEngine

    x = IndicXlitEngine(_settings())
    x.load()
    assert x.is_ready(), x.load_error
    return x


@pytest.fixture(scope="module")
def translator():
    from app.services.indictrans import IndicTrans2Engine

    t = IndicTrans2Engine(_settings())
    t.load()
    assert t.is_ready(), t.load_error
    return t


@pytest.fixture(scope="module")
def engines(translator, xlit):
    return translator, xlit


# ---------------- transliteration (IndicXlit) ----------------
@pytest.mark.parametrize(
    "telugu,roman",
    [
        ("నువ్వు ఎక్కడికి వెళ్తున్నావు?", "Nuvvu ekkadiki veltunnavu?"),
        ("నమస్కారం", "Namaskaram"),
    ],
)
def test_xlit_known(xlit, telugu, roman):
    assert xlit.to_roman(telugu) == roman


def test_xlit_keeps_english_numbers_punctuation(xlit):
    out = xlit.to_roman("నా WhatsApp నంబర్ 98765, సరేనా?")
    assert "WhatsApp" in out and "98765" in out and out.endswith("?") and "," in out
    assert not TELUGU.search(out)


def test_xlit_telugu_digits(xlit):
    assert "5" in xlit.to_roman("౫ గంటలకి")


# ---------------- translation (IndicTrans2) ----------------
@pytest.mark.parametrize(
    "text",
    [
        "Where are you going?",
        "Good morning!",
        "Please send me the documents by Friday.",
        "I will reach home at 7:30 pm.",
        "Can you call me after the meeting?",
    ],
)
def test_translate_returns_telugu(engines, text):
    out = engines[0].translate(text, "formal")
    print(f"\n{text} -> {out}")
    assert TELUGU.search(out)


def test_question_mark_preserved(engines):
    assert engines[0].translate("Where are you going?", "formal").rstrip().endswith("?")


def test_numbers_preserved(engines):
    out = engines[0].translate("The meeting is at 5 pm on 12 March.", "formal")
    print(f"\n-> {out}")
    assert "5" in out and "12" in out


def test_multi_sentence_and_newlines(engines):
    out = engines[0].translate("Hi.\nHow are you? I am fine.", "formal")
    print(f"\n-> {out!r}")
    assert out.count("\n") == 1


def test_casual_vs_formal(engines):
    formal = engines[0].translate("Where are you going?", "formal")
    casual = engines[0].translate("Where are you going?", "casual")
    print(f"\nformal: {formal}\ncasual: {casual}")
    assert formal != casual
    assert "మీరు" not in casual
    assert casual.rstrip("?").endswith("వు")  # familiar singular verb ending


def test_full_pipeline_latency(engines):
    t, x = engines
    start = time.perf_counter()
    roman = x.to_roman(t.translate("Where are you going?", "casual"))
    elapsed = time.perf_counter() - start
    print(f"\n{roman}  ({elapsed:.2f}s)")
    assert elapsed < 10
