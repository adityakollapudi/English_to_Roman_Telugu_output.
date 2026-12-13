"""Phase 7: run the shared integration cases through the Windows app's real ApiClient.

Usage (normally started by integration/run_all.py):
    set TC_CASES=...\\resolved_cases.json & set TC_OUT=...\\windows.json
    .venv\\Scripts\\python scripts\\integration_harness.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from teluguconnect_desktop.api import ApiClient, ApiError  # noqa: E402


def run_case(case: dict) -> dict:
    client = ApiClient(case["base_url"], access_key=case.get("access_key") or None, timeout=case["timeout_ms"] / 1000)
    started = time.perf_counter()
    try:
        if case["op"] == "health":
            body = client.health()
            out = {"ok": True, "status": body.get("status")}
        else:
            t = client.translate(case["text"], tone=case["tone"], output_format=case["output_format"])
            out = {"ok": True, "original": t.original, "telugu": t.telugu, "roman_telugu": t.roman_telugu}
    except ApiError as e:
        f = e.failure
        out = {"ok": False, "kind": f.kind, "message": f.message, "retryable": f.retryable,
               "retry_after": f.retry_after_seconds}
    finally:
        client.close()
    out["ms"] = round((time.perf_counter() - started) * 1000)
    return {"id": case["id"], **out}


def main() -> int:
    cases = json.loads(Path(os.environ["TC_CASES"]).read_text(encoding="utf-8"))
    results = [run_case(c) for c in cases]
    Path(os.environ["TC_OUT"]).write_text(
        json.dumps({"client": "windows", "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"windows: {len(results)} cases done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
