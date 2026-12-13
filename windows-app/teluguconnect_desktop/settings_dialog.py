"""Settings dialog. The server URL is tested before it is saved."""

from __future__ import annotations

from dataclasses import replace
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QKeySequenceEdit, QLabel,
    QLineEdit, QPushButton, QVBoxLayout,
)

from .api import ApiClient, ApiError, Failure, valid_access_key
from .settings import DEFAULT_BACKEND, Settings, access_key, normalize_backend_url, protect_access_key
from .win32 import HotkeyError, format_hotkey, parse_hotkey
from .worker import Worker

PRIVACY = (
    "• Only text you submit with <b>Translate</b> is sent to the server above.<br>"
    "• The app does not read your chats or watch your typing. The hotkey is registered with Windows; "
    "no keyboard hook is used.<br>"
    "• <b>Insert</b> pastes into the window you came from (Ctrl+V). <b>You</b> press Enter to send. "
    "Nothing is ever sent automatically.<br>"
    "• No translation history is stored. Only these settings are saved, in %APPDATA%\\TeluguConnect. "
    "The access key is stored encrypted for your Windows account."
)


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, client_factory: Callable[..., ApiClient], parent=None):
        super().__init__(parent)
        self.setWindowTitle("TeluguConnect settings")
        self.setMinimumWidth(520)
        self._original = settings
        self.result_settings: Settings | None = None
        self._client_factory = client_factory
        self._tested_url: str | None = settings.backend_url  # the saved URL counts as tested
        self._saved_key = access_key(settings)
        self.key_changed = False
        self.worker = Worker()
        self.worker.done.connect(self._on_test_done)
        self.worker.failed.connect(self._on_test_failed)
        self._test_id = 0

        layout = QVBoxLayout(self)
        server = QGroupBox("Translation server")
        sv = QVBoxLayout(server)
        row = QHBoxLayout()
        self.url = QLineEdit(settings.backend_url)
        self.url.setObjectName("url")
        self.url.setPlaceholderText("https://…")
        self.url.textChanged.connect(self._url_changed)
        self.test_btn = QPushButton("Test")
        self.test_btn.setObjectName("test")
        self.test_btn.clicked.connect(self.test_url)
        row.addWidget(self.url, 1)
        row.addWidget(self.test_btn)
        sv.addLayout(row)
        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("Access key (if required)"))
        self.key = QLineEdit(self._saved_key)
        self.key.setObjectName("accessKey")
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Leave empty for an open server")
        self.key.textChanged.connect(self._url_changed)
        key_row.addWidget(self.key, 1)
        sv.addLayout(key_row)
        hint = QLabel(f"Default: <code>{DEFAULT_BACKEND}</code>. Use https for any server that isn't on this computer or network.")
        hint.setWordWrap(True)
        sv.addWidget(hint)
        self.url_status = QLabel()
        self.url_status.setObjectName("urlStatus")
        self.url_status.setWordWrap(True)
        sv.addWidget(self.url_status)
        layout.addWidget(server)

        prefs = QGroupBox("Behaviour")
        form = QFormLayout(prefs)
        self.tone = QComboBox()
        self.tone.setObjectName("toneBox")
        self.tone.addItem("Casual: friends & family (నువ్వు)", "casual")
        self.tone.addItem("Formal: respectful (మీరు)", "formal")
        self.tone.setCurrentIndex(self.tone.findData(settings.tone))
        form.addRow("Default tone", self.tone)
        self.insert_choice = QComboBox()
        self.insert_choice.setObjectName("insertBox")
        self.insert_choice.addItem("Telugu script (తెలుగు)", "telugu")
        self.insert_choice.addItem("Roman Telugu (Telugu in English letters)", "roman")
        self.insert_choice.setCurrentIndex(self.insert_choice.findData(settings.insert_choice))
        form.addRow("Main Insert button", self.insert_choice)
        self.hotkey = QKeySequenceEdit(QKeySequence(settings.hotkey))
        self.hotkey.setObjectName("hotkey")
        self.hotkey.setMaximumSequenceLength(1)
        self.hotkey.setClearButtonEnabled(True)
        form.addRow("Open translator (global hotkey)", self.hotkey)
        self.hotkey_status = QLabel()
        self.hotkey_status.setObjectName("hotkeyStatus")
        form.addRow("", self.hotkey_status)
        self.paste = QCheckBox("Insert pastes into the window I came from (otherwise: copy only)")
        self.paste.setObjectName("paste")
        self.paste.setChecked(settings.paste_after_insert)
        form.addRow(self.paste)
        self.on_top = QCheckBox("Keep the translator above other windows")
        self.on_top.setChecked(settings.always_on_top)
        form.addRow(self.on_top)
        self.minimized = QCheckBox("Start in the system tray (hidden)")
        self.minimized.setChecked(settings.start_minimized)
        form.addRow(self.minimized)
        self.autostart = QCheckBox("Start with Windows")
        self.autostart.setObjectName("autostart")
        self.autostart.setChecked(settings.start_with_windows)
        form.addRow(self.autostart)
        layout.addWidget(prefs)

        privacy = QGroupBox("Privacy")
        pv = QVBoxLayout(privacy)
        p = QLabel(PRIVACY)
        p.setWordWrap(True)
        p.setTextFormat(Qt.TextFormat.RichText)
        pv.addWidget(p)
        layout.addWidget(privacy)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.save)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    # ------------------------------------------------------------------ url
    def _url_changed(self) -> None:
        ok, value = normalize_backend_url(self.url.text())
        unchanged = ok and value == self._original.backend_url and self.key.text().strip() == self._saved_key
        self._tested_url = self._original.backend_url if unchanged else None
        self.url_status.setText("" if self._tested_url else "Press Test before saving a new server.")

    def test_url(self) -> None:
        ok, value = normalize_backend_url(self.url.text())
        if not ok:
            self._status(value, "#c62828")
            return
        key = self.key.text().strip()
        if key and not valid_access_key(key):
            self._status("That access key doesn't look right. Paste it exactly as you received it.", "#c62828")
            return
        self.test_btn.setEnabled(False)
        self._status("Testing…", "")
        self._test_id = self.worker.submit(lambda: self._check(value, key))

    def _check(self, url: str, key: str) -> tuple[str, dict]:
        """Runs on the worker: health, then (with a key) an authenticated call that proves the key works."""
        client = self._client_factory(url, key or None)
        try:
            body = client.health()
            if body.get("auth_required") and not key:
                raise ApiError(Failure("unauthorized", "This server needs an access key. Ask the server's owner for one.", False))
            if key:
                client.server_settings()
            return url, body
        finally:
            close = getattr(client, "close", None)
            if close:
                close()

    def _on_test_done(self, rid: int, result: object) -> None:
        if rid != self._test_id:
            return
        self.test_btn.setEnabled(True)
        url, body = result  # type: ignore[misc]
        self._tested_url = url
        self.url.blockSignals(True)
        self.url.setText(url)
        self.url.blockSignals(False)
        note = " Plain http is fine for a local server; use https in production." if url.startswith("http://") else ""
        self._status(f"Connected ({body['status']}, API {body.get('version', '?')}).{note}",
                     "#2e7d32" if body["status"] == "ok" else "#b26a00")

    def _on_test_failed(self, rid: int, failure: Failure) -> None:
        if rid != self._test_id:
            return
        self.test_btn.setEnabled(True)
        self._tested_url = None
        self._status(f"Not saved: {failure.message}", "#c62828")

    def _status(self, text: str, color: str) -> None:
        self.url_status.setText(text)
        self.url_status.setStyleSheet(f"color: {color};" if color else "")

    # ----------------------------------------------------------------- save
    def hotkey_text(self) -> str:
        return self.hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText)

    def save(self) -> None:
        if not self._tested_url:
            self._status("Test the server before saving (or change the URL back).", "#c62828")
            return
        hotkey = self.hotkey_text() or self._original.hotkey
        try:
            parse_hotkey(hotkey)
            hotkey = format_hotkey(hotkey)
        except HotkeyError as exc:
            self.hotkey_status.setText(str(exc))
            self.hotkey_status.setStyleSheet("color: #c62828;")
            return
        key = self.key.text().strip()
        self.key_changed = key != self._saved_key
        self.result_settings = replace(
            self._original,
            backend_url=self._tested_url,
            access_key_dpapi=protect_access_key(key) if self.key_changed else self._original.access_key_dpapi,
            tone=self.tone.currentData(),
            insert_choice=self.insert_choice.currentData(),
            hotkey=hotkey,
            paste_after_insert=self.paste.isChecked(),
            always_on_top=self.on_top.isChecked(),
            start_minimized=self.minimized.isChecked(),
            start_with_windows=self.autostart.isChecked(),
        )
        self.accept()
