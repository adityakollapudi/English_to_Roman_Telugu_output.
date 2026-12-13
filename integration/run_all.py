"""Phase 7: run every client against the same backend and compare.

    py integration\\run_all.py                 # cross-client run (backend must be running)
    py integration\\run_all.py --suites        # also run each platform's own test suite first
    py integration\\run_all.py --clients chrome,windows
    set TC_ACCESS_KEY=tc_... & py integration\\run_all.py --backend https://api.example.com   # key-protected server

Steps
  1. check the backend is up (/health)
  2. start the fault server (shared fixtures, a slow endpoint) and find a port with nothing on it
  3. resolve cases.json -> results/resolved_cases.json
  4. call the backend directly for every live case -> results/reference.json
  5. run each client's harness (its real API client) -> results/<client>.json
  6. compare.py -> results/report.md; exit code 1 if any case failed

Standard library only; uses each project's own toolchain (.venv, node_modules, Gradle).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import compare  # noqa: E402
import fault_server  # noqa: E402

DEFAULT_TIMEOUT_MS = 15_000
STUDIO_JBR = Path(r"C:\Program Files\Android\Android Studio\jbr")


def log(msg: str) -> None:
    print(msg, flush=True)


def free_dead_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]  # closed on exit: nothing listens there


def http(method: str, url: str, body: dict | None = None, timeout: float = 60, key: str = "") -> tuple[int, dict | None, int]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    ms = round((time.perf_counter() - started) * 1000)
    try:
        return status, json.loads(raw.decode("utf-8")), ms
    except ValueError:
        return status, None, ms


def resolve(backend: str, fault: str, dead: str, access_key: str = "") -> list[dict]:
    out = []
    for c in json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]:
        server = c.get("server", "live")
        if server == "live":
            base = backend
        elif server == "dead":
            base = dead
        elif server == "slow":
            base = f"{fault}/slow"
        else:
            base = f"{fault}/fx/{server.split(':', 1)[1]}"
        text = c.get("text", "")
        if "text_repeat" in c:
            text = c["text_repeat"]["unit"] * c["text_repeat"]["times"]
        out.append({
            "id": c["id"], "op": c.get("op", "translate"), "server": server, "base_url": base, "text": text,
            "tone": c.get("tone", "casual"), "output_format": c.get("output_format", "both"),
            "timeout_ms": c.get("timeout_ms", DEFAULT_TIMEOUT_MS),
            "access_key": access_key if server == "live" else "",
        })
    return out


def reference_run(cases: list[dict]) -> dict:
    ref = {}
    for c in cases:
        if c["server"] != "live" or c["op"] != "translate":
            continue
        status, body, ms = http("POST", c["base_url"] + "/api/v1/translate", {
            "text": c["text"], "target_language": "te", "output_format": c["output_format"], "tone": c["tone"]},
            key=c["access_key"])
        ref[c["id"]] = {"status": status, "body": body, "ms": ms}
    return ref


def run(cmd: list[str], cwd: Path, env: dict, label: str, timeout: int = 900) -> tuple[int, str]:
    log(f"  $ {' '.join(cmd)}   (in {cwd.relative_to(ROOT)})")
    started = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
    except FileNotFoundError as e:
        return 127, f"{label}: {e}"
    except subprocess.TimeoutExpired:
        return 124, f"{label}: timed out after {timeout} s"
    out = (p.stdout or "") + (p.stderr or "")
    log(f"  {label}: exit {p.returncode} in {time.perf_counter() - started:.0f} s")
    return p.returncode, out


def base_env() -> dict:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    if "JAVA_HOME" not in env and STUDIO_JBR.is_dir():
        env["JAVA_HOME"] = str(STUDIO_JBR)
    return env


def venv_python(project: Path) -> str:
    p = project / ".venv" / "Scripts" / "python.exe"
    return str(p) if p.exists() else sys.executable


def client_commands(results: Path) -> dict[str, tuple[list[str], Path]]:
    cases, npx = results / "resolved_cases.json", shutil.which("npx") or "npx"
    return {
        "chrome": ([npx, "vite-node", "scripts/integration-harness.ts"], ROOT / "chrome-extension"),
        "windows": ([venv_python(ROOT / "windows-app"), "scripts/integration_harness.py"], ROOT / "windows-app"),
        "android": ([str(ROOT / "android" / "gradlew.bat"), ":app:testDebugUnitTest",
                     "--tests", "com.teluguconnect.keyboard.IntegrationHarnessTest", "--rerun", "--console=plain",
                     f"-Ptc.cases={cases}", f"-Ptc.out={results / 'android.json'}"], ROOT / "android"),
    }


def suite_commands() -> dict[str, tuple[list[str], Path]]:
    npm = shutil.which("npm") or "npm"
    return {
        "backend": ([venv_python(ROOT / "backend"), "-m", "pytest"], ROOT / "backend"),
        "chrome": ([npm, "test"], ROOT / "chrome-extension"),
        "windows": ([venv_python(ROOT / "windows-app"), "-m", "pytest"], ROOT / "windows-app"),
        "android": ([str(ROOT / "android" / "gradlew.bat"), "testDebugUnitTest", "lintDebug", "--console=plain"],
                    ROOT / "android"),
    }


def summary_line(out: str) -> str:
    """The line each tool prints with its totals: vitest, Gradle, then pytest."""
    for pat in (r"Tests\s+\d+ [^\n]*", r"BUILD (SUCCESSFUL|FAILED)[^\n]*", r"\d+ (passed|failed)[^\n]*"):
        hits = [m.group(0) for m in re.finditer(pat, out)]
        if hits:
            return hits[-1].strip(" =")
    return (out.strip().splitlines() or [""])[-1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", default="http://127.0.0.1:8000")
    ap.add_argument("--clients", default="chrome,windows,android")
    ap.add_argument("--suites", action="store_true", help="also run each platform's own tests first")
    ap.add_argument("--out", default=str(HERE / "results"))
    args = ap.parse_args()
    backend = args.backend.rstrip("/")
    results = Path(args.out).resolve()
    results.mkdir(parents=True, exist_ok=True)
    env = base_env()
    suite_failed = False

    if args.suites:
        log("== Platform test suites")
        for name, (cmd, cwd) in suite_commands().items():
            code, out = run(cmd, cwd, env, name, timeout=1800)
            (results / f"suite_{name}.log").write_text(out, encoding="utf-8")
            log(f"    {'PASS' if code == 0 else 'FAIL'}  {summary_line(out)}")
            suite_failed |= code != 0

    log("== Backend")
    try:
        status, body, _ = http("GET", backend + "/health", timeout=5)
    except OSError as e:
        log(f"  backend not reachable at {backend}: {e}\n  Start it first (docs/setup.md), then re-run.")
        return 2
    engines = (body or {}).get("engines", {})
    log(f"  {backend} -> {status} {(body or {}).get('status')} "
        f"({', '.join(f'{k}={v.get('name')}' for k, v in engines.items())})")
    if status != 200 or (body or {}).get("status") != "ok":
        log("  backend is not ready")
        return 2

    server, port = fault_server.start()
    fault = f"http://127.0.0.1:{port}"
    key = os.environ.get("TC_ACCESS_KEY", "").strip()  # env, not a flag: keeps it out of shell history / ps
    if (body or {}).get("auth_required") and not key:
        log("  this backend needs an access key: set TC_ACCESS_KEY and re-run")
        return 2
    cases = resolve(backend, fault, f"http://127.0.0.1:{free_dead_port()}", key)
    for stale in [results / f"{n}.json" for n in compare.CLIENTS]:
        stale.unlink(missing_ok=True)
    (results / "resolved_cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"  {len(cases)} cases, fault server on {fault}" + ("  (with access key)" if key else ""))

    http("POST", backend + "/api/v1/translate", {"text": "Hello"}, key=key)  # warm-up, so the first timing is fair
    log("== Reference (direct HTTP, no client code)")
    (results / "reference.json").write_text(
        json.dumps(reference_run(cases), ensure_ascii=False, indent=1), encoding="utf-8")

    log("== Clients")
    env.update(TC_CASES=str(results / "resolved_cases.json"))
    commands = client_commands(results)
    for name in [c.strip() for c in args.clients.split(",") if c.strip()]:
        cmd, cwd = commands[name]
        code, out = run(cmd, cwd, dict(env, TC_OUT=str(results / f"{name}.json")), name)
        (results / f"harness_{name}.log").write_text(out, encoding="utf-8")
        if code != 0:
            log(f"    harness failed, see {results / f'harness_{name}.log'}")
    server.shutdown()
    if key:  # don't leave the key on disk
        for c in cases:
            c["access_key"] = "<redacted>" if c["access_key"] else ""
        (results / "resolved_cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1), encoding="utf-8")

    log("== Compare")
    report, failed = compare.compare(results)
    (results / "report.md").write_text(report, encoding="utf-8")
    log("  " + report.splitlines()[2])
    log(f"  report: {results / 'report.md'}")
    return 1 if failed or suite_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
