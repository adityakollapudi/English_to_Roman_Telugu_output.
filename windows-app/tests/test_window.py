"""GUI tests (pytest-qt, offscreen) with a fake API client."""
import threading

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from teluguconnect_desktop.api import ApiError, Failure, Translation
from teluguconnect_desktop.main_window import TranslatorWindow
from teluguconnect_desktop.settings import Settings
from teluguconnect_desktop.settings_dialog import SettingsDialog


class FakeClient:
    def __init__(self):
        self.base_url = "http://127.0.0.1:8000"
        self.calls: list[tuple[str, str]] = []
        self.fail_with: Failure | None = None
        self.gate: threading.Event | None = None

    def translate(self, text, tone="casual", output_format="both"):
        self.calls.append((text, tone))
        if self.gate:
            self.gate.wait(5)
        if self.fail_with:
            raise ApiError(self.fail_with)
        te = "మీరు ఎక్కడికి వెళ్తున్నారు?" if tone == "formal" else f"తెలుగు:{text}"
        return Translation(text, te, f"roman:{text}", tone)

    def health(self):
        return {"status": "ok", "version": "0.1.0", "engines": {}}

    def server_settings(self):
        return {"limits": {"max_text_length": 50, "max_request_bytes": 16384}, "defaults": {}}


@pytest.fixture
def setup(qtbot):
    client = FakeClient()
    win = TranslatorWindow(Settings(), lambda: client)
    qtbot.addWidget(win)
    win.show()
    win.check_server()
    qtbot.waitUntil(lambda: "Server ready" in win.status.text())
    qtbot.waitUntil(lambda: win.max_length == 50)
    return win, client


def translate(qtbot, win, text):
    win.input.setPlainText(text)
    qtbot.mouseClick(win.translate_btn, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: win.translate_btn.text() == "Translate")


def test_translate_shows_both_and_sends_only_typed_text(qtbot, setup):
    win, client = setup
    assert not win.translate_btn.isEnabled()  # empty input
    translate(qtbot, win, "  Hello\nfriend  ")
    assert client.calls == [("Hello\nfriend", "casual")]
    assert win.cards["telugu"].text.text() == "తెలుగు:Hello\nfriend"
    assert win.cards["roman"].isVisible() and win.cards["telugu"].isVisible()


def test_nothing_is_sent_while_typing(qtbot, setup):
    win, client = setup
    qtbot.keyClicks(win.input, "Where are you going?")
    qtbot.wait(100)
    assert client.calls == []


def test_ctrl_enter_translates_and_ctrl_1_inserts(qtbot, setup):
    win, client = setup
    win.input.setPlainText("Hi")
    win.input.setFocus()
    qtbot.keyClick(win.input, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    qtbot.waitUntil(lambda: win.cards["telugu"].isVisible())
    with qtbot.waitSignal(win.insert_requested) as sig:
        qtbot.keyClick(win, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
    assert sig.args == ["తెలుగు:Hi"]
    with qtbot.waitSignal(win.insert_requested) as sig:
        qtbot.mouseClick(win.cards["roman"].insert_btn, Qt.MouseButton.LeftButton)
    assert sig.args == ["roman:Hi"]


def test_tone_switch_clears_old_result_and_is_used(qtbot, setup):
    win, client = setup
    translate(qtbot, win, "Where are you going?")
    with qtbot.waitSignal(win.tone_changed):
        qtbot.mouseClick(win.tone_buttons["formal"], Qt.MouseButton.LeftButton)
    assert not win.cards["telugu"].isVisible()
    translate(qtbot, win, "Where are you going?")
    assert client.calls[-1] == ("Where are you going?", "formal")
    assert "మీరు" in win.cards["telugu"].text.text()


def test_error_shows_message_retry_and_keeps_text(qtbot, setup):
    win, client = setup
    client.fail_with = Failure("network", "Can't reach the TeluguConnect server.", True)
    translate(qtbot, win, "Good morning")
    assert win.error_box.isVisible() and "Can't reach" in win.error_text.text()
    assert win.retry_btn.isVisible()
    assert win.input.toPlainText() == "Good morning"
    client.fail_with = None
    qtbot.mouseClick(win.retry_btn, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: win.cards["telugu"].isVisible())
    assert not win.error_box.isVisible()


def test_non_retryable_error_has_no_retry(qtbot, setup):
    win, client = setup
    client.fail_with = Failure("too_large", "Message too long.", False)
    translate(qtbot, win, "x")
    assert not win.retry_btn.isVisible()


def test_over_limit_disables_translate(qtbot, setup):
    win, _ = setup
    win.input.setPlainText("a" * 51)
    assert not win.translate_btn.isEnabled()
    assert win.count.text() == "51/50"


def test_stale_response_is_ignored(qtbot, setup):
    win, client = setup
    client.gate = threading.Event()
    win.input.setPlainText("first")
    win.translate()
    win.input.setPlainText("second")
    win.translate()  # supersedes "first"
    client.gate.set()
    qtbot.waitUntil(lambda: win.cards["telugu"].isVisible())
    win.worker.wait()
    qtbot.wait(50)
    assert win.cards["telugu"].text.text() == "తెలుగు:second"


def test_copy_puts_text_on_clipboard(qtbot, setup):
    win, _ = setup
    translate(qtbot, win, "Hi")
    qtbot.mouseClick(win.cards["roman"].copy_btn, Qt.MouseButton.LeftButton)
    assert QGuiApplication.clipboard().text() == "roman:Hi"
    assert win.note.text() == "Copied."


def test_target_label(setup):
    win, _ = setup
    win.set_target("WhatsApp.exe")
    assert "WhatsApp.exe" in win.target_label.text() and "you press Enter" in win.target_label.text()
    win.set_target(None)
    assert "clipboard" in win.target_label.text()


# ------------------------------------------------------------- settings dialog
class FakeHealthClient:
    def __init__(self, ok=True, auth_required=False, key=None, good_key="tc_good-key-123"):
        self.ok, self.auth_required, self.key, self.good_key = ok, auth_required, key, good_key

    def health(self):
        if not self.ok:
            raise ApiError(Failure("network", "Can't reach the TeluguConnect server.", True))
        return {"status": "ok", "version": "0.1.0", "engines": {}, "auth_required": self.auth_required}

    def server_settings(self):
        if self.auth_required and self.key != self.good_key:
            raise ApiError(Failure("unauthorized", "Access key missing or wrong. Check Settings.", False))
        return {"limits": {"max_text_length": 2000}}


def test_settings_requires_successful_test_for_new_url(qtbot):
    dlg = SettingsDialog(Settings(), lambda url, key=None: FakeHealthClient(ok=False))
    qtbot.addWidget(dlg)
    dlg.url.setText("https://api.example.com")
    dlg.save()
    assert dlg.result_settings is None and "Test the server" in dlg.url_status.text()
    dlg.test_url()
    qtbot.waitUntil(lambda: "Not saved" in dlg.url_status.text())
    dlg.save()
    assert dlg.result_settings is None


def test_settings_saves_tested_url_and_prefs(qtbot):
    dlg = SettingsDialog(Settings(), lambda url, key=None: FakeHealthClient(ok=True))
    qtbot.addWidget(dlg)
    dlg.url.setText("https://api.example.com/")
    dlg.test_url()
    qtbot.waitUntil(lambda: "Connected" in dlg.url_status.text())
    dlg.tone.setCurrentIndex(dlg.tone.findData("formal"))
    dlg.paste.setChecked(False)
    dlg.save()
    s = dlg.result_settings
    assert s is not None and s.backend_url == "https://api.example.com" and s.tone == "formal" and not s.paste_after_insert


def test_settings_rejects_plain_http_remote(qtbot):
    dlg = SettingsDialog(Settings(), lambda url, key=None: FakeHealthClient())
    qtbot.addWidget(dlg)
    dlg.url.setText("http://example.com")
    dlg.test_url()
    assert "https" in dlg.url_status.text()


def test_settings_rejects_shift_only_hotkey(qtbot):
    from PySide6.QtGui import QKeySequence
    dlg = SettingsDialog(Settings(), lambda url, key=None: FakeHealthClient())
    qtbot.addWidget(dlg)
    dlg.hotkey.setKeySequence(QKeySequence("Shift+T"))
    dlg.save()
    assert dlg.result_settings is None and "Ctrl, Alt or Win" in dlg.hotkey_status.text()


def test_settings_asks_for_key_when_server_requires_one(qtbot):
    dlg = SettingsDialog(Settings(), lambda url, key=None: FakeHealthClient(auth_required=True, key=key))
    qtbot.addWidget(dlg)
    dlg.url.setText("https://api.example.com")
    dlg.test_url()
    qtbot.waitUntil(lambda: "needs an access key" in dlg.url_status.text())
    dlg.key.setText("tc_wrong-key-999")
    dlg.test_url()
    qtbot.waitUntil(lambda: "Access key missing or wrong" in dlg.url_status.text())
    dlg.save()
    assert dlg.result_settings is None


def test_settings_saves_verified_key_encrypted(qtbot, isolated_config):
    from teluguconnect_desktop.settings import access_key, load_settings, save_settings, settings_path
    dlg = SettingsDialog(Settings(), lambda url, key=None: FakeHealthClient(auth_required=True, key=key))
    qtbot.addWidget(dlg)
    dlg.url.setText("https://api.example.com")
    dlg.key.setText("tc_good-key-123")
    dlg.test_url()
    qtbot.waitUntil(lambda: "Connected" in dlg.url_status.text())
    dlg.save()
    s = dlg.result_settings
    assert s is not None and dlg.key_changed and access_key(s) == "tc_good-key-123"
    save_settings(s)
    assert "tc_good-key-123" not in settings_path().read_text(encoding="utf-8")
    assert access_key(load_settings()) == "tc_good-key-123"


def test_changing_only_the_key_needs_a_new_test(qtbot):
    dlg = SettingsDialog(Settings(), lambda url, key=None: FakeHealthClient())
    qtbot.addWidget(dlg)
    dlg.key.setText("tc_some-key-123")
    dlg.save()
    assert dlg.result_settings is None and "Test the server" in dlg.url_status.text()
