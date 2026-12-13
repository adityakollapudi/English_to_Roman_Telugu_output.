"""Real-desktop check (not offscreen): global hotkey -> translate -> Insert pastes into
the window the user came from, with no Enter. Needs the backend running and an
unlocked desktop. Windows appear on screen for a few seconds.

    .venv\\Scripts\\python scripts\\desktop_check.py [--shots DIR]
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["TELUGUCONNECT_CONFIG_DIR"] = tempfile.mkdtemp(prefix="tc-check-")  # don't touch real settings

from PySide6.QtCore import QEvent, QObject, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QPlainTextEdit  # noqa: E402

from teluguconnect_desktop import win32  # noqa: E402
from teluguconnect_desktop.app import Controller  # noqa: E402
from teluguconnect_desktop.settings import Settings  # noqa: E402

ok = True


def check(name: str, cond: bool, detail: str = "") -> None:
    global ok
    ok &= bool(cond)
    print(f"[{'PASS' if cond else 'FAIL'}] {name}{(' - ' + detail) if detail else ''}")


class EnterCounter(QObject):
    count = 0

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            EnterCounter.count += 1
        return False


def press_hotkey() -> None:
    """Test-only: press Ctrl+Alt+T through Windows, like the user would."""
    keys = [(0x11, 0), (0x12, 0), (0x54, 0), (0x54, 2), (0x12, 2), (0x11, 2)]
    seq = (win32.INPUT * len(keys))(*[win32.INPUT(type=1, u=win32._INPUTUNION(ki=win32.KEYBDINPUT(wVk=vk, dwFlags=f))) for vk, f in keys])
    win32.user32.SendInput(len(keys), seq, ctypes.sizeof(win32.INPUT))


def wait(app: QApplication, cond, timeout: float = 30) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def focus_for_test(hwnd: int) -> None:
    """Test-only: a script started in the background may not take focus; tapping Alt
    first is the standard way test tools get it. The app itself never needs this:
    the user starts it, and the hotkey gives it the right to come to the front."""
    keys = [(0x12, 0), (0x12, 2)]
    seq = (win32.INPUT * 2)(*[win32.INPUT(type=1, u=win32._INPUTUNION(ki=win32.KEYBDINPUT(wVk=vk, dwFlags=f))) for vk, f in keys])
    win32.user32.SendInput(2, seq, ctypes.sizeof(win32.INPUT))
    win32.user32.SetForegroundWindow(hwnd)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots")
    args = ap.parse_args()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    chat = QPlainTextEdit()  # stand-in for a chat app's message box
    chat.setWindowTitle("Stand-in chat")
    chat.resize(500, 160)
    chat.move(80, 80)
    counter = EnterCounter()
    chat.installEventFilter(counter)
    chat.show()
    chat.activateWindow()
    chat.setFocus()
    wait(app, lambda: chat.isVisible(), 2)
    focus_for_test(int(chat.winId()))
    wait(app, lambda: win32.foreground_window() == int(chat.winId()), 5)
    check("stand-in chat is the foreground window", win32.foreground_window() == int(chat.winId()))

    controller = Controller(app, Settings())
    win = controller.window
    check("hotkey registered", controller.register_hotkey())
    check("server ready", wait(app, lambda: "Server ready" in win.status.text(), 60), win.status.text())

    press_hotkey()
    check("Ctrl+Alt+T opens the translator", wait(app, lambda: win.isVisible(), 5))
    check("translator remembers the chat window", controller.target_hwnd == int(chat.winId()))
    check("target shown to the user", "python" in win.target_label.text().lower(), win.target_label.text())
    check("translator has keyboard focus", wait(app, lambda: win.input.hasFocus(), 3))

    win.input.setPlainText("Can you call me at 7:30?")
    win.translate()
    check("translation arrives", wait(app, lambda: win.cards["telugu"].isVisible(), 60))
    telugu = win.cards["telugu"].text.text()
    check("Telugu result", any("ఀ" <= c <= "౿" for c in telugu) and "7:30" in telugu, telugu)

    if args.shots:
        Path(args.shots).mkdir(parents=True, exist_ok=True)
        win.grab().save(str(Path(args.shots) / "windows-translator.png"))

    win.cards["telugu"].insert_btn.click()
    check("Insert pasted into the chat window", wait(app, lambda: chat.toPlainText() == telugu, 5), repr(chat.toPlainText()))
    check("translator hid itself", not win.isVisible())
    check("no Enter was pressed in the chat", EnterCounter.count == 0)
    check("chat window got focus back", win32.foreground_window() == int(chat.winId()))

    press_hotkey()  # second time from the chat: opens again with the text selected
    check("hotkey again reopens with text selected",
          wait(app, lambda: win.isVisible(), 5) and win.input.textCursor().hasSelection())
    press_hotkey()  # pressed while the translator is in front: hides it
    check("hotkey toggles the translator off", wait(app, lambda: not win.isVisible(), 5))

    if args.shots:
        controller.open_settings  # noqa: B018 (dialog shot taken separately below)
        from teluguconnect_desktop.settings_dialog import SettingsDialog
        from teluguconnect_desktop.api import ApiClient
        dlg = SettingsDialog(Settings(), lambda url: ApiClient(url))
        dlg.show()
        wait(app, lambda: dlg.isVisible(), 2)
        app.processEvents()
        dlg.grab().save(str(Path(args.shots) / "windows-settings.png"))
        dlg.close()

    controller.quit()
    chat.close()
    print("ALL PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    QTimer.singleShot(0, lambda: None)
    sys.exit(main())
