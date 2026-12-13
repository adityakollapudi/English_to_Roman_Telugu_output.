"""Static guards for the privacy rules: they fail if code is added that hooks the
keyboard, presses Enter, logs message text or stores history."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "teluguconnect_desktop"
SOURCES = {p.name: p.read_text(encoding="utf-8") for p in SRC.glob("*.py")}


def test_no_keyboard_hooks_or_keylogging_libraries():
    for name, src in SOURCES.items():
        assert not re.search(r"SetWindowsHookEx|WH_KEYBOARD|GetKeyboardState|pynput|import keyboard", src), name


def test_only_ctrl_v_is_ever_sent():
    for name, src in SOURCES.items():
        assert not re.search(r"VK_RETURN|0x0D\b|keybd_event", src), name
    # SendInput is used in exactly one place, with Ctrl and V only.
    assert [n for n, s in SOURCES.items() if "SendInput(" in s and "argtypes" not in s.split("SendInput(")[1][:20]] == ["win32.py"]
    paste = SOURCES["win32.py"].split("def paste_into")[1]
    assert "_key(VK_CONTROL), _key(VK_V), _key(VK_V, up=True), _key(VK_CONTROL, up=True)" in paste


def test_logging_never_includes_text():
    for name, src in SOURCES.items():
        for call in re.findall(r"log\.\w+\(([^)]*)\)", src):
            assert not re.search(r"\btext\b|toPlainText|telugu|roman|original|message\b", call), (name, call)


def test_no_history_storage():
    for name, src in SOURCES.items():
        if name == "settings.py":
            continue
        assert not re.search(r"write_text|open\([^)]*['\"]w|sqlite|QSettings|pickle", src), name


def test_window_contents_of_other_apps_are_not_read():
    for name, src in SOURCES.items():
        assert not re.search(r"GetWindowText|WM_GETTEXT|UIAutomation|GetClipboardData", src), name
