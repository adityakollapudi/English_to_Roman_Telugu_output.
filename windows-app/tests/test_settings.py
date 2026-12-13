import json

import pytest

from teluguconnect_desktop.settings import Settings, load_settings, normalize_backend_url, save_settings, settings_path
from teluguconnect_desktop.win32 import HotkeyError, format_hotkey, parse_hotkey


@pytest.mark.parametrize("raw,url", [
    ("http://127.0.0.1:8000", "http://127.0.0.1:8000"),
    ("http://localhost:8000/", "http://localhost:8000"),
    ("http://192.168.1.20:8000", "http://192.168.1.20:8000"),
    ("https://api.example.com/", "https://api.example.com"),
    ("  https://api.example.com/tc  ", "https://api.example.com/tc"),
])
def test_url_accepted(raw, url):
    assert normalize_backend_url(raw) == (True, url)


@pytest.mark.parametrize("raw,reason", [
    ("api.example.com", "full URL"),
    ("http://api.example.com", "https"),
    ("ftp://example.com", "https"),
    ("https://user:pw@api.example.com", "credentials"),
    ("https://api.example.com/?key=1", "credentials"),
    ("https://api.example.com:99999", "full URL"),
])
def test_url_rejected(raw, reason):
    ok, msg = normalize_backend_url(raw)
    assert not ok and reason in msg


def test_roundtrip_and_location(isolated_config):
    s = Settings(tone="formal", hotkey="Ctrl+Shift+Y", paste_after_insert=False)
    save_settings(s)
    assert settings_path().parent == isolated_config
    assert load_settings() == s


def test_corrupt_or_hostile_file_falls_back_safely(isolated_config):
    isolated_config.mkdir(parents=True)
    settings_path().write_text("{not json", encoding="utf-8")
    assert load_settings() == Settings()
    settings_path().write_text(json.dumps({
        "tone": "angry", "insert_choice": 5, "backend_url": "http://evil.example.com", "unknown": 1, "always_on_top": "yes",
    }), encoding="utf-8")
    assert load_settings() == Settings()


def test_only_preferences_are_saved(isolated_config):
    save_settings(Settings())
    assert set(json.loads(settings_path().read_text(encoding="utf-8"))) == set(Settings().__dict__)


@pytest.mark.parametrize("text,expected", [
    ("Ctrl+Alt+T", (0x2 | 0x1, ord("T"))),
    ("ctrl + shift + y", (0x2 | 0x4, ord("Y"))),
    ("Alt+F9", (0x1, 0x78)),
    ("Win+Space", (0x8, 0x20)),
])
def test_parse_hotkey(text, expected):
    assert parse_hotkey(text) == expected


@pytest.mark.parametrize("text", ["T", "Shift+T", "Ctrl+Alt+", "Hyper+T", "Ctrl+Alt+Enter"])
def test_bad_hotkeys(text):
    with pytest.raises(HotkeyError):
        parse_hotkey(text)


def test_format_hotkey():
    assert format_hotkey("ctrl+alt+t") == "Ctrl+Alt+T"
    assert format_hotkey("alt+f9") == "Alt+F9"


def test_access_key_encrypted_with_dpapi(isolated_config):
    from teluguconnect_desktop.settings import access_key, protect_access_key
    s = Settings(access_key_dpapi=protect_access_key("tc_secret-key-42"))
    save_settings(s)
    raw = settings_path().read_text(encoding="utf-8")
    assert "tc_secret-key-42" not in raw and "secret" not in raw
    assert access_key(load_settings()) == "tc_secret-key-42"
    assert access_key(Settings(access_key_dpapi="bm90IGRwYXBp")) == ""  # garbage / other PC -> no key, no crash
    assert protect_access_key("") == "" and access_key(Settings()) == ""
