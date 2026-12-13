"""The translator window.

Privacy: text is sent only when the user presses Translate / Ctrl+Enter.
Nothing is translated while typing and nothing is stored.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from .api import ApiClient, Failure, Translation
from .settings import Settings
from .worker import Worker

DEFAULT_MAX = 2000

STYLE = """
QWidget#root { font-size: 10pt; }
QLabel.section { color: palette(placeholder-text); font-size: 8.5pt; font-weight: 600; letter-spacing: .5px; }
QLabel.muted { color: palette(placeholder-text); font-size: 9pt; }
QLabel#count[over="true"] { color: #c62828; font-weight: 600; }
QFrame.card { border: 1px solid palette(mid); border-radius: 8px; background: palette(alternate-base); }
QLabel.result { font-size: 13pt; }
QLabel.result[lang="te"] { font-family: "Nirmala UI"; font-size: 15pt; }
QFrame#error { border: 1px solid #c62828; border-radius: 8px; }
QLabel#errorText { color: #c62828; }
QLabel#note[kind="ok"] { color: #2e7d32; }
QLabel#note[kind="warn"] { color: #b26a00; }
QPushButton { padding: 5px 12px; }
QPushButton#primary, QPushButton[primary="true"] { font-weight: 600; }
QPushButton.tone { padding: 4px 14px; }
"""


def _label(text: str, cls: str) -> QLabel:
    lab = QLabel(text)
    lab.setProperty("class", cls)
    return lab


class ResultCard(QFrame):
    insert_clicked = Signal(str)
    copy_clicked = Signal(str)

    def __init__(self, title: str, key: str, lang: str | None, shortcut: str):
        super().__init__()
        self.key = key
        self.setProperty("class", "card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.addWidget(_label(title.upper(), "section"))
        self.text = QLabel()
        self.text.setProperty("class", "result")
        if lang:
            self.text.setProperty("lang", lang)
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        self.text.setObjectName(f"result_{key}")
        layout.addWidget(self.text)
        row = QHBoxLayout()
        self.insert_btn = QPushButton("Insert")
        self.insert_btn.setObjectName(f"insert_{key}")
        self.insert_btn.setToolTip(f"Paste into the window you came from ({shortcut})")
        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setObjectName(f"copy_{key}")
        row.addWidget(self.insert_btn)
        row.addWidget(self.copy_btn)
        row.addStretch()
        layout.addLayout(row)
        self.insert_btn.clicked.connect(lambda: self.insert_clicked.emit(self.text.text()))
        self.copy_btn.clicked.connect(lambda: self.copy_clicked.emit(self.text.text()))

    def set_primary(self, primary: bool) -> None:
        self.insert_btn.setProperty("primary", primary)
        self.insert_btn.setDefault(primary)
        self.insert_btn.style().unpolish(self.insert_btn)
        self.insert_btn.style().polish(self.insert_btn)


class TranslatorWindow(QWidget):
    """Emits insert_requested(text); the app decides where it goes (paste or clipboard)."""

    insert_requested = Signal(str)
    settings_requested = Signal()
    tone_changed = Signal(str)

    def __init__(self, settings: Settings, client_factory: Callable[[], ApiClient], worker: Worker | None = None):
        super().__init__()
        self.settings = settings
        self._client_factory = client_factory
        self.worker = worker or Worker()
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self._pending: dict[int, str] = {}   # request id -> kind
        self._translate_id = 0
        self.max_length = DEFAULT_MAX
        self.last_result: Translation | None = None
        self._build()
        self.apply_settings(settings)

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        self.setObjectName("root")
        self.setWindowTitle("TeluguConnect")
        self.setStyleSheet(STYLE)
        self.setMinimumWidth(420)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("<b>TeluguConnect</b>")
        title.setTextFormat(Qt.TextFormat.RichText)
        header.addWidget(title)
        header.addWidget(_label("English → తెలుగు", "muted"))
        header.addStretch()
        self.status = _label("● Checking server…", "muted")
        self.status.setObjectName("status")
        header.addWidget(self.status)
        self.settings_btn = QPushButton("Settings")
        self.settings_btn.setObjectName("settings")
        self.settings_btn.clicked.connect(self.settings_requested)
        header.addWidget(self.settings_btn)
        outer.addLayout(header)

        outer.addWidget(_label("ENGLISH", "section"))
        self.input = QPlainTextEdit()
        self.input.setObjectName("input")
        self.input.setPlaceholderText("Type your message in English…  (Ctrl+Enter to translate)")
        self.input.setTabChangesFocus(True)
        self.input.setFixedHeight(96)
        self.input.textChanged.connect(self._update_count)
        outer.addWidget(self.input)

        row = QHBoxLayout()
        self.tone_group = QButtonGroup(self)
        self.tone_group.setExclusive(True)
        self.tone_buttons: dict[str, QPushButton] = {}
        for key, label, tip in (("casual", "Casual", "Friends & family (నువ్వు)"), ("formal", "Formal", "Respectful (మీరు)")):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setToolTip(tip)
            b.setObjectName(f"tone_{key}")
            b.setProperty("class", "tone")
            self.tone_group.addButton(b)
            self.tone_buttons[key] = b
            b.clicked.connect(lambda _=False, k=key: self._set_tone(k))
            row.addWidget(b)
        row.addStretch()
        self.count = QLabel()
        self.count.setObjectName("count")
        self.count.setProperty("class", "muted")
        row.addWidget(self.count)
        self.translate_btn = QPushButton("Translate")
        self.translate_btn.setObjectName("primary")
        self.translate_btn.setToolTip("Ctrl+Enter")
        self.translate_btn.clicked.connect(self.translate)
        row.addWidget(self.translate_btn)
        outer.addLayout(row)

        self.error_box = QFrame()
        self.error_box.setObjectName("error")
        eb = QHBoxLayout(self.error_box)
        eb.setContentsMargins(10, 6, 10, 6)
        self.error_text = QLabel()
        self.error_text.setObjectName("errorText")
        self.error_text.setWordWrap(True)
        self.retry_btn = QPushButton("Retry")
        self.retry_btn.setObjectName("retry")
        self.retry_btn.clicked.connect(self.translate)
        eb.addWidget(self.error_text, 1)
        eb.addWidget(self.retry_btn)
        self.error_box.hide()
        outer.addWidget(self.error_box)

        self.cards = {
            "telugu": ResultCard("Telugu", "telugu", "te", "Ctrl+1"),
            "roman": ResultCard("Roman Telugu", "roman", None, "Ctrl+2"),
        }
        for card in self.cards.values():
            card.insert_clicked.connect(self._insert)
            card.copy_clicked.connect(self.copy)
            card.hide()
            outer.addWidget(card)

        self.note = QLabel()
        self.note.setObjectName("note")
        self.note.setWordWrap(True)
        outer.addWidget(self.note)
        self.target_label = _label("", "muted")
        self.target_label.setObjectName("target")
        self.target_label.setWordWrap(True)
        outer.addWidget(self.target_label)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        outer.addWidget(spacer)

        QShortcut(QKeySequence("Ctrl+Return"), self, self.translate)
        QShortcut(QKeySequence("Ctrl+Enter"), self, self.translate)
        QShortcut(QKeySequence("Ctrl+1"), self, lambda: self._insert_key("telugu"))
        QShortcut(QKeySequence("Ctrl+2"), self, lambda: self._insert_key("roman"))
        QShortcut(QKeySequence("Escape"), self, self.hide)
        self._update_count()

    # ------------------------------------------------------------ settings
    def apply_settings(self, settings: Settings) -> None:
        self.settings = settings
        self.tone_buttons[settings.tone].setChecked(True)
        for key, card in self.cards.items():
            card.set_primary(key == settings.insert_choice)
        flags = self.windowFlags()
        on_top = bool(flags & Qt.WindowType.WindowStaysOnTopHint)
        if on_top != settings.always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, settings.always_on_top)

    def _set_tone(self, tone: str) -> None:
        if tone == self.settings.tone:
            return
        self.settings.tone = tone
        self.tone_changed.emit(tone)
        self._clear_results()  # the old result was for the other tone

    def set_target(self, name: str | None) -> None:
        """Show where Insert will go: a program name, or clipboard only."""
        if name:
            self.target_label.setText(f"Insert pastes into: {name}  ·  you press Enter to send")
        else:
            self.target_label.setText("Insert copies to the clipboard. Tip: open this window with the hotkey "
                                      f"({self.settings.hotkey}) from your chat to paste directly.")

    # -------------------------------------------------------------- status
    def check_server(self) -> None:
        self.status.setText("● Checking server…")
        rid = self.worker.submit(lambda: self._client_factory().health())
        self._pending[rid] = "health"
        rid = self.worker.submit(lambda: self._client_factory().server_settings())
        self._pending[rid] = "settings"

    # ----------------------------------------------------------- translate
    def _update_count(self) -> None:
        n = len(self.input.toPlainText())
        over = n > self.max_length
        self.count.setText(f"{n}/{self.max_length}")
        self.count.setProperty("over", "true" if over else "false")
        self.count.style().unpolish(self.count)
        self.count.style().polish(self.count)
        self.translate_btn.setEnabled(bool(self.input.toPlainText().strip()) and not over and not self._busy())

    def _busy(self) -> bool:
        return "translate" in self._pending.values()

    def translate(self) -> None:
        text = self.input.toPlainText().strip()
        if not text or len(self.input.toPlainText()) > self.max_length:
            return
        tone = self.settings.tone
        self._pending = {k: v for k, v in self._pending.items() if v != "translate"}  # supersede
        rid = self.worker.submit(lambda: self._client_factory().translate(text, tone=tone))
        self._pending[rid] = "translate"
        self._translate_id = rid
        self.error_box.hide()
        self._set_note("")
        self.translate_btn.setText("Translating…")
        self.translate_btn.setEnabled(False)
        for card in self.cards.values():
            card.setEnabled(False)

    def _on_done(self, rid: int, result: object) -> None:
        kind = self._pending.pop(rid, None)
        if kind == "health":
            ok = isinstance(result, dict) and result.get("status") == "ok"
            self.status.setText("● Server ready" if ok else "● Server starting / degraded")
            self.status.setStyleSheet("color: #2e7d32;" if ok else "color: #b26a00;")
        elif kind == "settings":
            self.max_length = int(result["limits"]["max_text_length"])  # type: ignore[index]
            self._update_count()
        elif kind == "translate" and rid == self._translate_id:
            assert isinstance(result, Translation)
            self.last_result = result
            self._finish_translate()
            for key, value in (("telugu", result.telugu), ("roman", result.roman_telugu)):
                card = self.cards[key]
                card.text.setText(value or "")
                card.setVisible(bool(value))
            self.adjustSize()

    def _on_failed(self, rid: int, failure: Failure) -> None:
        kind = self._pending.pop(rid, None)
        if kind == "health":
            self.status.setText(f"● {failure.message}")
            self.status.setStyleSheet("color: #c62828;")
        elif kind == "translate" and rid == self._translate_id:
            self._finish_translate()
            self._clear_results()
            self.error_text.setText(failure.message)
            self.retry_btn.setVisible(failure.retryable)
            self.error_box.show()

    def _finish_translate(self) -> None:
        self.translate_btn.setText("Translate")
        for card in self.cards.values():
            card.setEnabled(True)
        self._update_count()

    def _clear_results(self) -> None:
        self.last_result = None
        for card in self.cards.values():
            card.hide()
            card.text.clear()

    # ------------------------------------------------------- insert / copy
    def _insert_key(self, key: str) -> None:
        card = self.cards[key]
        if card.isVisible() and card.isEnabled() and card.text.text():
            self._insert(card.text.text())

    def _insert(self, text: str) -> None:
        if text:
            self.insert_requested.emit(text)

    def copy(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self._set_note("Copied.", "ok")

    def _set_note(self, text: str, kind: str = "") -> None:
        self.note.setText(text)
        self.note.setProperty("kind", kind)
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)

    def show_note(self, text: str, kind: str = "") -> None:
        self._set_note(text, kind)

    # ------------------------------------------------------------ showing
    def present(self) -> None:
        """Show, focus the input and select its text so typing replaces the last message."""
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()
        self.input.selectAll()
        QTimer.singleShot(0, self.activateWindow)
