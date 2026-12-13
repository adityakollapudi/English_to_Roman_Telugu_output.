from app.services.text_utils import contains_telugu, has_meaningful_content, normalize_text


def test_normalize_collapses_spaces_and_trims():
    assert normalize_text("  hi   there \t ") == "hi there"


def test_normalize_keeps_newlines_but_limits_blank_lines():
    assert normalize_text("a\n\n\n\nb") == "a\n\nb"


def test_normalize_strips_zero_width_space_but_keeps_zwnj():
    assert normalize_text("a​b") == "ab"
    assert normalize_text("a‌b") == "a‌b"


def test_meaningful_content():
    assert has_meaningful_content("5")
    assert has_meaningful_content("నమస్తే")
    assert not has_meaningful_content("?!")


def test_contains_telugu():
    assert contains_telugu("hello నమస్తే")
    assert not contains_telugu("hello")
