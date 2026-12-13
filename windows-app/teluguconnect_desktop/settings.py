"""User preferences, stored as JSON in %APPDATA%\\TeluguConnect\\settings.json.

Only preferences live here: never message text or translation history. The optional
access key is stored encrypted with Windows DPAPI (readable only by this Windows user).
"""

from __future__ import annotations

import base64
import ctypes
import ipaddress
import json
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from urllib.parse import urlsplit

try:  # release builds: scripts/release.ps1 writes _release.py with the production server
    from ._release import DEFAULT_BACKEND  # type: ignore[import-not-found]
except ImportError:
    DEFAULT_BACKEND = "http://127.0.0.1:8000"


@dataclass
class Settings:
    backend_url: str = DEFAULT_BACKEND
    tone: str = "casual"                 # casual | formal
    insert_choice: str = "telugu"        # telugu | roman: what Enter-to-insert / the main button uses
    hotkey: str = "Ctrl+Alt+T"
    paste_after_insert: bool = True      # paste into the previous window (Ctrl+V), never Enter
    always_on_top: bool = True
    start_minimized: bool = False        # start in the tray
    start_with_windows: bool = False
    access_key_dpapi: str = ""           # access key, DPAPI-encrypted + base64 (never plain text)


def settings_path() -> Path:
    base = os.environ.get("TELUGUCONNECT_CONFIG_DIR") or os.path.join(os.environ.get("APPDATA", str(Path.home())), "TeluguConnect")
    return Path(base) / "settings.json"


def load_settings(path: Path | None = None) -> Settings:
    path = path or settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    known = {f.name: f for f in fields(Settings)}
    defaults = Settings()
    values = {}
    for key, value in data.items():
        if key in known and isinstance(value, type(getattr(defaults, key))):
            values[key] = value
    s = Settings(**values)
    if s.tone not in ("casual", "formal"):
        s.tone = defaults.tone
    if s.insert_choice not in ("telugu", "roman"):
        s.insert_choice = defaults.insert_choice
    if not normalize_backend_url(s.backend_url)[0]:
        s.backend_url = defaults.backend_url
    return s


def save_settings(settings: Settings, path: Path | None = None) -> None:
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
    os.replace(tmp, path)  # atomic: never leaves a half-written file


def _is_local(host: str) -> bool:
    if host in ("localhost",) or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private


def normalize_backend_url(raw: str) -> tuple[bool, str]:
    """(ok, normalized_url) or (False, reason). Plain http only for local/LAN servers."""
    raw = raw.strip()
    try:
        parts = urlsplit(raw)
        _ = parts.port  # raises on a bad port
    except ValueError:
        return False, "Enter a full URL, e.g. https://api.example.com"
    if parts.scheme not in ("http", "https") or not parts.hostname:
        if not parts.scheme or not parts.netloc:
            return False, "Enter a full URL, e.g. https://api.example.com"
        return False, "The URL must start with https://"
    if parts.username or parts.password or parts.query or parts.fragment:
        return False, "Remove credentials, ? or # from the URL."
    if parts.scheme == "http" and not _is_local(parts.hostname):
        return False, "Use https:// (plain http is only allowed for local development servers)."
    return True, f"{parts.scheme}://{parts.netloc}{parts.path}".rstrip("/")


# ------------------------------------------------------------------ access key (DPAPI)
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


_ENTROPY = b"TeluguConnect access key"


def _dpapi(data: bytes, protect: bool) -> bytes:
    if sys.platform != "win32":
        raise OSError("DPAPI is only available on Windows")
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    src = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    ent = _Blob(len(_ENTROPY), ctypes.cast(ctypes.create_string_buffer(_ENTROPY, len(_ENTROPY)), ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    # flags 0x1 = CRYPTPROTECT_UI_FORBIDDEN
    if not fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out)):
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def protect_access_key(key: str) -> str:
    return base64.b64encode(_dpapi(key.encode("utf-8"), True)).decode("ascii") if key else ""


def access_key(settings: Settings) -> str:
    """The plain key, or "" if none is set or it can't be decrypted (e.g. copied from another PC)."""
    if not settings.access_key_dpapi:
        return ""
    try:
        return _dpapi(base64.b64decode(settings.access_key_dpapi), False).decode("utf-8")
    except (OSError, ValueError):
        return ""
