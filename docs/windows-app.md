# Phase 5 – Windows desktop app

Python 3.11 · PySide6 6.12 (Qt 6) · httpx · PyInstaller. Source: `windows-app/`.

## 1. What it does

A tray app for any Windows program: WhatsApp Desktop, WhatsApp Web, Telegram, email, and so on.

1. In your chat, press **Ctrl+Alt+T** (configurable). The translator opens and remembers which window you came from.
2. Type English and press **Ctrl+Enter**. You get Telugu script and Roman Telugu.
3. Click **Insert** (or press **Ctrl+1** for Telugu, **Ctrl+2** for Roman). The translator hides, returns to your chat, and pastes (Ctrl+V).
4. Check the text and **press Enter yourself**. The app never sends.

Also:
- **Copy** buttons.
- Casual/Formal toggle; the choice is remembered.
- **Esc** hides the window; the hotkey toggles it.
- Closing the window keeps the app in the tray. Left-click the tray icon to show or hide; right-click for Open, Settings, Quit.
- Only one copy runs: launching it again shows the running copy.
- Settings: server URL (tested before saving), default tone, main Insert output, hotkey, paste-or-copy, keep on top, start in the tray, start with Windows.
- Follows Windows light/dark mode and the accent colour. Telugu uses Nirmala UI.

If the translator was opened from the tray rather than the hotkey, it doesn't know where you came from. Insert then only copies, and the window says so.

## 2. Run from source

```powershell
cd windows-app
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m teluguconnect_desktop
```
Expected: the tray icon (indigo **తె**) appears, the translator opens bottom-right, and the header shows **● Server ready** (green) when the backend is running.

## 3. Build the .exe

```powershell
.\.venv\Scripts\pyinstaller TeluguConnect.spec --noconfirm
.\dist\TeluguConnect\TeluguConnect.exe --smoke-test ; echo $LASTEXITCODE
```
Expected: `dist\TeluguConnect\` (~96 MB, no Python needed) and exit code `0` (Qt starts, icon loads, backend translates).
Distribute the whole `dist\TeluguConnect` folder (zip it). An installer and code signing come in Phase 8.
Without signing, Windows SmartScreen shows "Windows protected your PC": click *More info → Run anyway*.

## 4. Architecture

| File | Role |
|---|---|
| `api.py` | HTTP client, same rules as the extension: 15 s timeout, no auto-retry, strict validation, user-facing messages |
| `worker.py` | runs API calls on a thread pool; request ids so superseded results are ignored |
| `main_window.py` | translator window (input, tone, results, Insert/Copy, errors with Retry) |
| `settings_dialog.py` | settings; a new server URL must pass **Test** before it can be saved |
| `settings.py` | JSON in `%APPDATA%\TeluguConnect\settings.json` (preferences only, atomic write, hostile values ignored) |
| `win32.py` | `RegisterHotKey`, foreground window, Ctrl+V via `SendInput`, start-with-Windows (HKCU Run key) |
| `single_instance.py` | QLocalServer: one copy per user |
| `app.py` | tray, hotkey filter, Insert flow, logging, `--minimized`, `--smoke-test` |

**Insert flow:**
1. Copy the text to the clipboard.
2. Check that the remembered window still exists, then hide the translator.
3. Wait until you've released Ctrl/Alt/Shift.
4. Bring that window to the front and confirm it actually is in front. If not, nothing is typed: the window comes back with "press Ctrl+V".
5. Send Ctrl+V once.

The translation stays on the clipboard.

## 5. Privacy and security

| Requirement | How | Enforced by |
|---|---|---|
| No keystroke monitoring | hotkey via `RegisterHotKey`: Windows reports only our combination. No keyboard hooks | `test_privacy.py` (no `SetWindowsHookEx`, pynput, keyboard) |
| Send only submitted text | requests only on Translate / Ctrl+Enter | `test_window.py::test_nothing_is_sent_while_typing` |
| Never auto-send | only Ctrl+V is ever synthesised; no Enter/Return anywhere | `test_privacy.py`, desktop check counts Enter = 0 |
| Don't read other apps | only the target window's *program name* is read (shown as "Insert pastes into: WhatsApp.exe"); no window text, no clipboard reading | `test_privacy.py` |
| No history | text only in memory; the only file written is settings.json | `test_privacy.py`, `test_settings.py` |
| Logs without content | `%LOCALAPPDATA%\TeluguConnect\app.log`: start/exit, hotkey, error kinds; never text | `test_privacy.py` |
| Secure transport | https required except local/LAN; no redirects followed; no credentials in URL | `test_settings.py` |
| No secrets in the client | none stored | n/a |
| Single instance | local socket restricted to the current user | `single_instance.py` |

## 6. Tests

```powershell
.\.venv\Scripts\python -m pytest                    # 61 tests, offscreen, no backend needed
$env:RUN_LIVE="1"; .\.venv\Scripts\python -m pytest tests\test_live_backend.py   # 3 tests, backend running
.\.venv\Scripts\python scripts\desktop_check.py      # real desktop: hotkey + paste (see below)
```

- `test_api.py`: all 13 shared fixtures (the same as the Chrome extension), timeout, network error, no retry, request shape.
- `test_settings.py`: URL rules, corrupt or hostile settings file, hotkey parsing.
- `test_window.py`: GUI with a fake client. Translate, Ctrl+Enter, Ctrl+1/2, tone switch, error + Retry, over-limit, stale responses, copy, settings dialog (untested URL can't be saved, Shift-only hotkey refused).
- `test_privacy.py`: static guards.

### Real-desktop check: run it yourself once
`scripts\desktop_check.py` opens a stand-in chat window and presses the real Ctrl+Alt+T. It translates with the live backend, clicks Insert, and checks the Telugu text was pasted into the chat with no Enter. It prints PASS/FAIL per step.

**It cannot run from inside the Claude app.** Processes started there are not allowed to see the foreground
window or send keystrokes (`SendInput` returns "access denied"), so run it from a normal PowerShell window.
Hotkey registration, the live translation and the packaged exe *were* verified from inside the app.

## 7. Manual checklist (WhatsApp Desktop or Web)

| # | Step | Expected |
|---|---|---|
| 1 | Start `TeluguConnect.exe` | tray icon; translator bottom-right; ● Server ready |
| 2 | Click into a WhatsApp chat ("Message yourself"), press Ctrl+Alt+T | translator in front; footer "Insert pastes into: WhatsApp.exe" (or chrome.exe) |
| 3 | Type "Where are you going?", Ctrl+Enter | Telugu + Roman in 1–3 s |
| 4 | Ctrl+1 | translator hides, Telugu appears in the chat box, **not sent** |
| 5 | Press Enter yourself | sent normally |
| 6 | Ctrl+Alt+T again | translator opens with the old text selected, so typing replaces it |
| 7 | Formal, translate, Ctrl+2 | Roman inserted; formal wording (meeru) |
| 8 | Stop the backend, translate | "Can't reach the TeluguConnect server." + Retry; text kept |
| 9 | Close the window (X) | still in the tray; hotkey still works |
| 10 | Launch the exe again | the running copy shows; no second tray icon |
| 11 | Settings → hotkey Ctrl+Shift+Y → Save | new hotkey works, old one doesn't |
| 12 | Settings → Start with Windows, sign out/in | app starts in the tray |
| 13 | Switch Windows to dark mode | readable dark UI |

## 8. Common errors

| Symptom | Cause | Fix |
|---|---|---|
| Tray message "Ctrl+Alt+T is already used by another app" | hotkey taken (another app, some keyboard layouts use Ctrl+Alt = AltGr) | Settings → pick another, e.g. Ctrl+Shift+Y |
| Insert only copies | opened from the tray, or "Insert pastes…" turned off | open with the hotkey from your chat |
| "Couldn't switch to that window" | the target app is elevated (Run as administrator) | Windows blocks pasting into admin apps from a normal app; press Ctrl+V yourself |
| ● Can't reach the TeluguConnect server | backend not running / wrong URL | start the backend; Settings → Test |
| "Translator is starting or unavailable" | models loading | wait 20–40 s, Retry |
| SmartScreen warning on the exe | unsigned build | More info → Run anyway (signing in Phase 8) |
| `desktop_check.py`: "foreground window" FAIL | run from inside the Claude app or another restricted shell | run from a normal PowerShell window |
| Boxes instead of Telugu | Nirmala UI missing (very old Windows) | Windows 10+ includes it |

## Phase 8: access key and release build

- **Access key:** Settings has an *Access key (if required)* field. It is verified with the server when you
  press Test, and stored **encrypted with Windows DPAPI** in `settings.json` (only your Windows account can
  read it).
- **Release:** `.\scripts\release.ps1 -BackendUrl https://your-server [-CertThumbprint <sha1>]` runs the
  tests, builds with your server as the default, signs the exe if you have a code-signing certificate, and
  writes `release\TeluguConnect-windows-<version>.zip`. Without a certificate, SmartScreen shows "More info →
  Run anyway". See [deployment.md](deployment.md).
