"""Application controller: tray icon, global hotkey, insert/paste, settings.

Run:  python -m teluguconnect_desktop [--minimized] [--smoke-test]
"""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import APP_NAME, __version__, win32
from .api import ApiClient, ApiError
from .main_window import TranslatorWindow
from .settings import Settings, access_key, load_settings, save_settings
from .settings_dialog import SettingsDialog
from .single_instance import SingleInstance

log = logging.getLogger("teluguconnect")
HOTKEY_ID = 0x5443  # 'TC'


def resource_dir() -> Path:
    base = getattr(sys, "_MEIPASS", None)  # PyInstaller
    return Path(base) / "assets" if base else Path(__file__).resolve().parent / "assets"


def setup_logging() -> None:
    """Log events and error kinds only; never message text."""
    folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / "app.log", maxBytes=256_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def nativeEventFilter(self, event_type: QByteArray | bytes, message: int):  # noqa: N802 (Qt API)
        if bytes(event_type) == b"windows_generic_MSG":
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == win32.WM_HOTKEY and msg.wParam == HOTKEY_ID:
                QTimer.singleShot(0, self.callback)
                return True, 0
        return False, 0


class Controller:
    def __init__(self, app: QApplication, settings: Settings):
        self.app = app
        self.settings = settings
        self.client = ApiClient(settings.backend_url, access_key=access_key(settings))
        self.target_hwnd = 0
        self.icon = QIcon(str(resource_dir() / "icon.ico"))
        app.setWindowIcon(self.icon)

        self.window = TranslatorWindow(settings, lambda: self.client)
        self.window.setWindowIcon(self.icon)
        self.window.insert_requested.connect(self.insert)
        self.window.settings_requested.connect(self.open_settings)
        self.window.tone_changed.connect(lambda _t: save_settings(self.settings))
        self.window.set_target(None)
        self.window.resize(460, 300)

        self.tray = QSystemTrayIcon(self.icon)
        self.tray.setToolTip(f"{APP_NAME} – {settings.hotkey} to translate")
        menu = QMenu()
        menu.addAction(QAction("Open translator", menu, triggered=lambda: self.show_window(None)))
        menu.addAction(QAction("Settings…", menu, triggered=self.open_settings))
        menu.addSeparator()
        menu.addAction(QAction("Quit", menu, triggered=self.quit))
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()
        self.menu = menu

        self.hotkey_filter = HotkeyFilter(self.on_hotkey)
        app.installNativeEventFilter(self.hotkey_filter)
        self.hotkey_hwnd = int(self.window.winId())
        self.register_hotkey()
        self.window.check_server()

    # ------------------------------------------------------------- hotkey
    def register_hotkey(self) -> bool:
        win32.unregister_hotkey(self.hotkey_hwnd, HOTKEY_ID)
        try:
            win32.register_hotkey(self.hotkey_hwnd, HOTKEY_ID, self.settings.hotkey)
            log.info("hotkey registered")
            return True
        except win32.HotkeyError as exc:
            log.warning("hotkey not registered: %s", exc)
            self.tray.showMessage(APP_NAME, str(exc), QSystemTrayIcon.MessageIcon.Warning)
            return False

    def on_hotkey(self) -> None:
        fg = win32.foreground_window()
        if self.window.isVisible() and fg == int(self.window.winId()):
            self.window.hide()
            return
        self.show_window(fg)

    def show_window(self, target_hwnd: int | None) -> None:
        own = int(self.window.winId())
        self.target_hwnd = target_hwnd if target_hwnd and target_hwnd != own else 0
        name = win32.window_process_name(self.target_hwnd) if self.target_hwnd and self.settings.paste_after_insert else None
        self.window.set_target(name)
        self.window.show_note("")
        if not self.window.isVisible():
            self._place_window()
        self.window.present()

    def _place_window(self) -> None:
        screen = QGuiApplication.screenAt(self.window.cursor().pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        size = self.window.sizeHint().expandedTo(self.window.size())
        self.window.move(area.right() - size.width() - 24, area.bottom() - max(size.height(), 420) - 24)

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.window.isVisible():
                self.window.hide()
            else:
                self.show_window(None)

    # ------------------------------------------------------------- insert
    def insert(self, text: str) -> None:
        """Copy, then (if enabled and we know where the user came from) paste with Ctrl+V.
        Never presses Enter: the user sends the message."""
        QGuiApplication.clipboard().setText(text)
        if not (self.settings.paste_after_insert and win32.window_exists(self.target_hwnd)):
            self.window.show_note("Copied. Click in your chat and press Ctrl+V.", "ok")
            return
        target = self.target_hwnd
        self.window.hide()
        QTimer.singleShot(80, lambda: self._paste(target))

    def _paste(self, target: int) -> None:
        if win32.paste_into(target):
            log.info("inserted via paste")
            return
        log.info("paste failed; clipboard only")
        self.window.present()
        self.window.show_note("Couldn't switch to that window. The text is copied: press Ctrl+V in your chat.", "warn")

    # ----------------------------------------------------------- settings
    def open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, lambda url, key=None: ApiClient(url, access_key=key))
        dlg.setWindowIcon(self.icon)
        if not dlg.exec() or dlg.result_settings is None:
            return
        old_autostart = self.settings.start_with_windows
        new = dlg.result_settings
        self.settings.__dict__.update(new.__dict__)  # keep the same object (window holds it)
        save_settings(self.settings)
        if new.backend_url != self.client.base_url or dlg.key_changed:
            self.client.close()
            self.client = ApiClient(new.backend_url, access_key=access_key(self.settings))
            self.window.check_server()
        self.window.apply_settings(self.settings)
        self.register_hotkey()
        self.tray.setToolTip(f"{APP_NAME} – {self.settings.hotkey} to translate")
        if new.start_with_windows != old_autostart:  # touch the registry only when the user changed it
            try:
                win32.set_autostart(new.start_with_windows)
            except OSError as exc:
                log.warning("autostart change failed: %s", type(exc).__name__)
        log.info("settings saved")

    def quit(self) -> None:
        win32.unregister_hotkey(self.hotkey_hwnd, HOTKEY_ID)
        self.tray.hide()
        self.client.close()
        self.app.quit()


def smoke_test(settings: Settings) -> int:
    """Packaging check: Qt starts, the icon loads, the backend answers."""
    app = QApplication.instance() or QApplication(sys.argv)
    ok_icon = not QIcon(str(resource_dir() / "icon.ico")).isNull()
    client = ApiClient(settings.backend_url, access_key=access_key(settings))
    try:
        health = client.health()
        t = client.translate("Hello", tone="casual")
        print(f"qt={app.applicationVersion() or 'ok'} icon={ok_icon} health={health['status']} "
              f"translate={'ok' if t.telugu else 'empty'}")
        return 0 if ok_icon and t.telugu else 1
    except ApiError as exc:
        print(f"icon={ok_icon} backend error: {exc.failure.kind}")
        return 2
    finally:
        client.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=APP_NAME)
    parser.add_argument("--minimized", action="store_true", help="start in the system tray")
    parser.add_argument("--smoke-test", action="store_true", help="check startup + backend, then exit")
    args = parser.parse_args(argv)

    if win32.IS_WINDOWS:  # own taskbar identity (not "python.exe") and crisp text on HiDPI
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TeluguConnect.Desktop")

    settings = load_settings()
    if args.smoke_test:
        return smoke_test(settings)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)  # closing the window keeps the tray app running

    instance = SingleInstance()
    if instance.notify_running_instance():
        return 0
    instance.listen()
    setup_logging()
    log.info("start %s", __version__)

    if not QSystemTrayIcon.isSystemTrayAvailable():
        log.warning("no system tray")
    controller = Controller(app, settings)
    instance.activated.connect(lambda: controller.show_window(None))
    if not (args.minimized or settings.start_minimized):
        controller.show_window(None)
    else:
        controller.tray.showMessage(APP_NAME, f"Running in the tray. Press {settings.hotkey} to translate.",
                                    QSystemTrayIcon.MessageIcon.Information, 4000)
    code = app.exec()
    log.info("exit")
    return code
