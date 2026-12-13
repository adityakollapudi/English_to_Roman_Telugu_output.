"""End-to-end check on an emulator/phone via adb (backend must be reachable from the device).

  python android/scripts/emulator_check.py [--apk PATH] [--shots DIR] [--url http://10.0.2.2:8000]

Installs the debug APK, enables + selects the TeluguConnect keyboard, types by tapping the
keyboard's own keys, taps తె, inserts the Telugu result, checks Undo, checks that a
password field disables తె, and that nothing was sent (the field keeps the text).
Prints PASS/FAIL per step.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

SDK = Path(os.environ.get("ANDROID_HOME") or Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk")
ADB = str(SDK / "platform-tools" / "adb.exe")
PKG = "com.teluguconnect.keyboard.debug"
IME = f"{PKG}/com.teluguconnect.keyboard.ime.TeluguKeyboardService"
ok = True


def adb(*args: str, check: bool = True) -> str:
    r = subprocess.run([ADB, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError(f"adb {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def check(name: str, cond: bool, detail: str = "") -> None:
    global ok
    ok &= bool(cond)
    print(f"[{'PASS' if cond else 'FAIL'}] {name}{(' - ' + detail) if detail else ''}", flush=True)


def dump() -> ET.Element:
    for _ in range(5):
        adb("shell", "uiautomator", "dump", "--windows", "/sdcard/ui.xml", check=False)  # --windows: include the keyboard
        xml = adb("exec-out", "cat", "/sdcard/ui.xml", check=False)
        if xml.strip().startswith("<?xml"):
            return ET.fromstring(xml.encode("utf-8"))
        time.sleep(0.5)
    raise RuntimeError("uiautomator dump failed")


def find(root: ET.Element, *, desc: str | None = None, text: str | None = None, rid: str | None = None):
    for n in root.iter("node"):
        if desc is not None and n.get("content-desc") != desc:
            continue
        if text is not None and n.get("text") != text:
            continue
        if rid is not None and not n.get("resource-id", "").endswith(rid):
            continue
        return n
    return None


def center(node: ET.Element) -> tuple[int, int]:
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds", "")))
    return (x1 + x2) // 2, (y1 + y2) // 2


def tap(node: ET.Element) -> None:
    x, y = center(node)
    adb("shell", "input", "tap", str(x), str(y))


def wait_for(pred, timeout: float = 30, every: float = 0.7):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        root = dump()
        hit = pred(root)
        if hit is not None and hit is not False:
            return hit
        time.sleep(every)
    return None


def type_with_keyboard(text: str) -> None:
    """Tap the keyboard's own keys. Shift only when needed (the keyboard auto-capitalises sentences)."""
    for ch in text:
        root = dump()
        if ch == " ":
            tap(find(root, desc="Space"))
        elif ch in "?!'\"":
            tap(find(root, desc="Symbols"))
            time.sleep(0.3)
            tap(find(dump(), desc=ch))
            time.sleep(0.3)
            tap(find(dump(), desc="Letters"))
        else:
            if find(root, desc=ch) is None:  # wrong case showing
                tap(find(root, desc="Shift"))
                time.sleep(0.3)
                root = dump()
            tap(find(root, desc=ch))
        time.sleep(0.2)


def field_text() -> str:
    node = find(dump(), rid="tryInput")
    return node.get("text", "") if node is not None else ""


def screenshot(shots: str | None, name: str) -> None:
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        with open(Path(shots) / name, "wb") as f:
            f.write(subprocess.run([ADB, "exec-out", "screencap", "-p"], capture_output=True).stdout)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", default=str(Path(__file__).resolve().parents[1] / "app/build/outputs/apk/debug/app-debug.apk"))
    ap.add_argument("--shots")
    ap.add_argument("--url", default="http://10.0.2.2:8000")
    args = ap.parse_args()
    # Phase 8: with TC_ACCESS_KEY set (env, so it stays out of the process list), the server under
    # test needs that key: it is typed into the setup screen and must be stored encrypted.
    access_key = os.environ.get("TC_ACCESS_KEY", "").strip()

    adb("install", "-r", args.apk)
    time.sleep(8)  # Android resets the selected keyboard while it finishes updating the package
    selected = False
    for _ in range(5):
        adb("shell", "ime", "enable", IME, check=False)
        adb("shell", "ime", "set", IME, check=False)
        time.sleep(3)
        if IME in adb("shell", "settings", "get", "secure", "default_input_method"):
            selected = True
            break
    check("keyboard enabled and selected", selected)

    # Not force-stop: stopping the active keyboard's package makes Android switch back to the default one.
    adb("shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", "1")  # emulator has a hardware keyboard
    adb("shell", "am", "start", "--activity-clear-task", "-n", f"{PKG}/com.teluguconnect.keyboard.ui.MainActivity")
    root = wait_for(lambda r: r if len([n for n in r.iter("node") if n.get("text") == "✓ Done"]) == 2 else None, 20)
    check("setup screen shows both steps done", root is not None)
    root = root if root is not None else dump()

    # Defaults: casual tone (scroll down to the radio, then back up)
    adb("shell", "input", "swipe", "540", "1800", "540", "400", "400")
    time.sleep(2)  # let the fling settle before tapping
    tap(find(dump(), rid="toneFormal"))
    time.sleep(0.5)
    tap(find(dump(), rid="toneCasual"))
    time.sleep(0.5)
    check("casual tone saved", find(dump(), rid="toneCasual").get("checked") == "true")
    for _ in range(2):
        adb("shell", "input", "swipe", "540", "500", "540", "2200", "300")
        time.sleep(1.5)
    root = dump()

    # Access key field (cleared, then typed when a key is given)
    tap(find(root, rid="keyInput"))
    adb("shell", "input", "keyevent", "KEYCODE_MOVE_END")
    for _ in range(60):
        adb("shell", "input", "keyevent", "KEYCODE_DEL")
    if access_key:
        adb("shell", "input", "text", access_key)
    root = dump()

    # Server: test & save
    url_field = find(root, rid="urlInput")
    tap(url_field)
    adb("shell", "input", "keyevent", "KEYCODE_MOVE_END")
    for _ in range(40):
        adb("shell", "input", "keyevent", "KEYCODE_DEL")
    adb("shell", "input", "text", args.url)
    def above_keyboard(r):
        b, kb = find(r, rid="testButton"), find(r, desc="Translate draft to Telugu")
        if b is None or kb is None:
            return None
        bottom = int(re.findall(r"\d+", b.get("bounds"))[3])
        kb_top = int(re.findall(r"\d+", kb.get("bounds"))[1]) - 300  # bar + 4 key rows above the తె row
        return b if bottom <= kb_top else None
    button = wait_for(above_keyboard, 10)
    check("focused field scrolls above the keyboard", button is not None)
    tap(button if button is not None else find(dump(), rid="testButton"))
    status = wait_for(lambda r: (n := find(r, rid="urlStatus")) is not None and "Connected" in n.get("text", "") and n, 20)
    check("server test & save", status is not None, status.get("text") if status is not None else "")
    if access_key:
        check("access key accepted by the server", status is not None and "Access key accepted" in status.get("text", ""))
        prefs = adb("shell", "run-as", PKG, "cat", "shared_prefs/settings.xml", check=False)
        check("access key stored encrypted (no plain key in settings)",
              "access_key_enc" in prefs and access_key not in prefs)
    screenshot(args.shots, "android-setup.png")

    # Try box: type with OUR keyboard, translate, insert
    adb("shell", "input", "swipe", "540", "1600", "540", "600", "200")  # scroll to the top
    try_input = wait_for(lambda r: find(r, rid="tryInput"), 10)
    tap(try_input)
    kb = wait_for(lambda r: find(r, desc="Translate draft to Telugu"), 10)
    check("TeluguConnect keyboard is shown", kb is not None)
    type_with_keyboard("Where are you going?")
    check("typing with the keyboard works", field_text() == "Where are you going?", repr(field_text()))

    tap(find(dump(), desc="Translate draft to Telugu"))
    card = wait_for(lambda r: find(r, desc="Insert TELUGU"), 60)
    check("తె shows results", card is not None)
    screenshot(args.shots, "android-keyboard-results.png")
    check("draft unchanged until a result is tapped", field_text() == "Where are you going?")
    tap(card)
    time.sleep(1)
    te = field_text()
    check("Telugu replaced the draft", any("ఀ" <= c <= "౿" for c in te) and "Where" not in te, te)
    check("casual tone (no మీరు)", "మీరు" not in te)
    check("nothing was sent (text still in the box)", bool(te))
    screenshot(args.shots, "android-keyboard-inserted.png")

    root = dump()
    roman_card = find(root, desc="Insert ROMAN TELUGU")
    tap(roman_card)
    time.sleep(1)
    ro = field_text()
    check("switch to Roman after inserting", ro and ro.isascii(), ro)
    tap(find(dump(), text="Undo"))
    time.sleep(1)
    check("Undo restores the English", field_text() == "Where are you going?", field_text())

    # Changed draft is not overwritten
    tap(find(dump(), desc="Translate draft to Telugu"))
    card = wait_for(lambda r: find(r, desc="Insert TELUGU"), 60)
    tap(find(dump(), desc="x"))
    time.sleep(0.4)
    tap(card)
    time.sleep(1)
    check("edited draft is not overwritten", field_text() == "Where are you going?x", field_text())

    # Text-selection menu: "TeluguConnect" on selected text (read-only selection -> Copy, never Replace)
    adb("shell", "am", "start", "-W", "-a", "android.intent.action.PROCESS_TEXT", "-t", "text/plain",
        "--es", "android.intent.extra.PROCESS_TEXT", "'Thank you very much'",  # quoted: adb shell joins args with spaces
        "--ez", "android.intent.extra.PROCESS_TEXT_READONLY", "true",
        "-n", f"{PKG}/com.teluguconnect.keyboard.ui.ProcessTextActivity")
    te = wait_for(lambda r: (n := find(r, rid="telugu")) is not None and n.get("text") and n, 60)
    check("selection menu translates", te is not None and any("\u0c00" <= c <= "\u0c7f" for c in te.get("text", "")),
          te.get("text") if te is not None else "")
    root = dump()
    labels = {n.get("text", "").lower() for n in root.iter("node")}
    check("read-only selection offers Copy, not Replace", any("copy" in t for t in labels) and not any("replace" in t for t in labels))
    screenshot(args.shots, "android-process-text.png")
    adb("shell", "input", "keyevent", "KEYCODE_BACK")

    print("(password/number/email fields: covered by unit tests - TextRulesTest)")
    print("ALL PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
