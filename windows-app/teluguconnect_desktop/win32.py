"""Small Win32 helpers (ctypes, no extra packages).

Privacy: the global hotkey uses RegisterHotKey, so Windows tells us ONLY when our
own key combination is pressed. There is no keyboard hook: the app cannot see
anything else the user types. Pasting sends Ctrl+V only; Enter is never sent.
"""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes

IS_WINDOWS = sys.platform == "win32"

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY = 0x0312
VK_CONTROL, VK_V = 0x11, 0x56
INPUT_KEYBOARD, KEYEVENTF_KEYUP = 1, 0x2

_MODIFIERS = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT, "win": MOD_WIN}
_NAMED_KEYS = {"space": 0x20, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22}


class HotkeyError(ValueError):
    pass


def parse_hotkey(text: str) -> tuple[int, int]:
    """'Ctrl+Alt+T' -> (modifiers, virtual key). Requires Ctrl/Alt/Win + one key."""
    parts = [p.strip().lower() for p in text.replace(" ", "").split("+") if p.strip()]
    if len(parts) < 2:
        raise HotkeyError("Use at least one modifier, e.g. Ctrl+Alt+T")
    mods = 0
    for p in parts[:-1]:
        if p not in _MODIFIERS:
            raise HotkeyError(f"Unknown modifier '{p}'. Use Ctrl, Alt, Shift or Win.")
        mods |= _MODIFIERS[p]
    if not mods & (MOD_CONTROL | MOD_ALT | MOD_WIN):
        raise HotkeyError("Include Ctrl, Alt or Win (Shift alone would block normal typing).")
    key = parts[-1]
    if len(key) == 1 and key.isalnum():
        vk = ord(key.upper())
    elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x70 + int(key[1:]) - 1
    elif key in _NAMED_KEYS:
        vk = _NAMED_KEYS[key]
    else:
        raise HotkeyError(f"Unsupported key '{parts[-1]}'. Use a letter, digit, F1–F24 or Space.")
    return mods, vk


def format_hotkey(text: str) -> str:
    """Normalise spelling: 'ctrl + alt + t' -> 'Ctrl+Alt+T'."""
    parse_hotkey(text)
    names = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}
    parts = [p.strip() for p in text.replace(" ", "").split("+") if p.strip()]
    key = parts[-1]
    key = key.upper() if len(key) <= 3 else key.capitalize()
    return "+".join([names[p.lower()] for p in parts[:-1]] + [key])


if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    ULONG_PTR = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class MOUSEINPUT(ctypes.Structure):  # only to give INPUT its full size
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def register_hotkey(hwnd: int, hotkey_id: int, text: str) -> None:
    mods, vk = parse_hotkey(text)
    if not IS_WINDOWS:
        raise HotkeyError("Global hotkeys are only supported on Windows.")
    if not user32.RegisterHotKey(hwnd, hotkey_id, mods | MOD_NOREPEAT, vk):
        raise HotkeyError(f"{format_hotkey(text)} is already used by another app. Pick another in Settings.")


def unregister_hotkey(hwnd: int, hotkey_id: int) -> None:
    if IS_WINDOWS:
        user32.UnregisterHotKey(hwnd, hotkey_id)


def foreground_window() -> int:
    return int(user32.GetForegroundWindow() or 0) if IS_WINDOWS else 0


def window_exists(hwnd: int) -> bool:
    return bool(IS_WINDOWS and hwnd and user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd))


def window_process_name(hwnd: int) -> str | None:
    """'WhatsApp.exe' for a window, shown so the user knows where Insert will paste.
    Reads the program name only, never window contents."""
    if not IS_WINDOWS or not hwnd:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1]
        return None
    finally:
        kernel32.CloseHandle(handle)


def _key(vk: int, up: bool = False) -> "INPUT":
    return INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(wVk=vk, dwFlags=KEYEVENTF_KEYUP if up else 0)))


def _modifiers_released(timeout: float = 1.0) -> None:
    """Wait until the user has let go of Ctrl/Alt/Shift/Win (e.g. after Ctrl+Enter),
    otherwise our Ctrl+V could become Ctrl+Alt+V etc."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
            return
        time.sleep(0.02)


def paste_into(hwnd: int, wait: float = 1.0) -> bool:
    """Bring `hwnd` to the front and press Ctrl+V once. Never presses Enter.
    Returns False if the window could not be brought to the front (nothing is typed then)."""
    if not window_exists(hwnd):
        return False
    _modifiers_released()
    user32.SetForegroundWindow(hwnd)
    deadline = time.monotonic() + wait
    while foreground_window() != hwnd:
        if time.monotonic() > deadline:
            return False  # don't type into whatever window happens to be in front
        time.sleep(0.02)
    time.sleep(0.05)
    seq = (INPUT * 4)(_key(VK_CONTROL), _key(VK_V), _key(VK_V, up=True), _key(VK_CONTROL, up=True))
    return user32.SendInput(4, seq, ctypes.sizeof(INPUT)) == 4


# ------------------------------------------------------------- start with Windows
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "TeluguConnect"


def autostart_command() -> str:
    if getattr(sys, "frozen", False):  # PyInstaller exe
        return f'"{sys.executable}" --minimized'
    pythonw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pythonw}" -m teluguconnect_desktop --minimized'


def set_autostart(enabled: bool) -> None:
    if not IS_WINDOWS:
        return
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, RUN_VALUE)
            except FileNotFoundError:
                pass
