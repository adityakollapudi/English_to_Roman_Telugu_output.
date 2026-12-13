"""API reliability / load test against a running backend.

Sends a mix of valid translations (from the evaluation set), transliterations and
deliberately bad requests from several concurrent clients, then reports status
codes, unexpected responses, latency percentiles and throughput.

Usage (from backend/, server running):
  python scripts/load_test.py --url http://127.0.0.1:8000 --clients 4 --requests 60
  python scripts/load_test.py --burst 20     # Phase 8: N translations at the same moment
  (set TC_ACCESS_KEY when the server needs an access key)

Burst mode checks the busy guard: every request must be answered (200, or 503 "busy" /
429 at once) and no client may wait longer than the apps' 15 s timeout.
"""

import argparse
import json
import os
import random
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

EVAL_SET = Path(__file__).resolve().parent.parent.parent / "shared" / "test-data" / "eval" / "eval_set_v1.jsonl"

BAD_REQUESTS = [  # (description, kwargs, expected status)
    ("empty text", {"json": {"text": ""}}, 422),
    ("unknown tone", {"json": {"text": "Hi", "tone": "angry"}}, 422),
    ("extra field", {"json": {"text": "Hi", "debug": True}}, 422),
    ("not json", {"content": b"{oops", "headers": {"Content-Type": "application/json"}}, 422),
    ("oversized body", {"content": b'{"text":"' + b"a" * 20000 + b'"}', "headers": {"Content-Type": "application/json"}}, 413),
    ("too long text", {"json": {"text": "word " * 500}}, 422),
]


def auth_headers() -> dict:
    """Access key from the TC_ACCESS_KEY environment variable (not a flag, so it stays out of the process list)."""
    key = os.environ.get("TC_ACCESS_KEY", "").strip()
    return {"Authorization": f"Bearer {key}"} if key else {}


def build_jobs(n: int) -> list[tuple]:
    items = [json.loads(line) for line in EVAL_SET.read_text(encoding="utf-8").splitlines() if line.strip()]
    rng = random.Random(42)
    jobs = []
    for i in range(n):
        roll = rng.random()
        if roll < 0.15:
            jobs.append(("bad",) + rng.choice(BAD_REQUESTS))
        elif roll < 0.25:
            jobs.append(("transliterate", "/api/v1/transliterate", {"json": {"text": "నువ్వు ఎక్కడికి వెళ్తున్నావు?"}}, 200))
        else:
            it = rng.choice(items)
            # The API rejects input with no letter or digit (e.g. "👍") with 422 by design.
            expected = 200 if any(ch.isalnum() for ch in it["text"]) else 422
            jobs.append(("translate", "/api/v1/translate", {"json": {"text": it["text"], "tone": it["tone"]}}, expected))
    return jobs


CLIENT_TIMEOUT_MS = 15_000  # what the Chrome, Windows and Android apps wait


def burst(url: str, n: int) -> int:
    texts = ["Where are you going?", "Did you eat?", "Please send me the report by tomorrow.",
             "Meet me at 5 pm on 12 March, bring 2 tickets.", "I will call you once I board the train."]
    barrier = __import__("threading").Barrier(n)

    def one(i: int):
        with httpx.Client(base_url=url, timeout=60, headers=auth_headers()) as c:
            barrier.wait()
            start = time.perf_counter()
            try:
                r = c.post("/api/v1/translate", json={"text": f"{texts[i % len(texts)]} ({i})"})
                code = r.status_code
                err = (r.json().get("error") or {}).get("code") if code != 200 else None
            except Exception as exc:
                code, err = f"EXC {type(exc).__name__}", None
            return code, err, (time.perf_counter() - start) * 1000

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=n) as pool:
        results = list(pool.map(one, range(n)))
    ok = [ms for code, _, ms in results if code == 200]
    rejected = [ms for code, _, ms in results if code in (429, 503)]
    other = [(code, err) for code, err, _ in results if code not in (200, 429, 503)]
    slowest = max(ms for *_, ms in results)
    report = {
        "burst": n, "wall_seconds": round(time.perf_counter() - t0, 1),
        "status_codes": dict(Counter(f"{c} {e}" if e else str(c) for c, e, _ in results)),
        "answered_ms": {"n": len(ok), "p50": round(statistics.median(ok)) if ok else 0,
                        "max": round(max(ok)) if ok else 0},
        "rejected_ms_max": round(max(rejected)) if rejected else 0,
        "slowest_ms": round(slowest),
        "within_client_timeout": slowest < CLIENT_TIMEOUT_MS,
    }
    print(json.dumps(report, indent=2))
    return 0 if not other and report["within_client_timeout"] else 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--clients", type=int, default=4)
    ap.add_argument("--requests", type=int, default=60)
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--burst", type=int, default=0, help="send N translations at once and report")
    args = ap.parse_args()
    if args.burst:
        sys.exit(burst(args.url, args.burst))

    client = httpx.Client(base_url=args.url, timeout=args.timeout, headers=auth_headers())
    if client.get("/health").json().get("status") != "ok":
        sys.exit("backend not healthy")

    def do(job):
        kind = job[0]
        if kind == "bad":
            _, desc, kwargs, expected = job
            path = "/api/v1/translate"
        else:
            kind, path, kwargs, expected = job
            desc = kind
        start = time.perf_counter()
        try:
            r = client.post(path, **kwargs)
            status, body = r.status_code, r.json() if r.headers.get("content-type", "").startswith("application/json") else None
        except Exception as exc:  # network errors / timeouts
            status, body = f"EXC {type(exc).__name__}", None
        elapsed = (time.perf_counter() - start) * 1000
        ok = status == expected and (status != 200 or (body and (body.get("telugu") or body.get("roman_telugu"))))
        ok = ok and (status == 200 or (body and "error" in body and "code" in body["error"]))
        return kind, desc, status, expected, ok, elapsed

    jobs = build_jobs(args.requests)
    jobs += [("bad",) + case for case in BAD_REQUESTS]  # every error case at least once
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.clients) as pool:
        results = list(pool.map(do, jobs))
    wall = time.perf_counter() - t0

    unexpected = [r for r in results if not r[4]]
    lat = {k: [r[5] for r in results if r[0] == k and r[4]] for k in ("translate", "transliterate", "bad")}

    def pct(v, p):
        return round(sorted(v)[min(len(v) - 1, int(p * len(v)))]) if v else 0

    report = {
        "url": args.url, "clients": args.clients, "requests": len(results),
        "wall_seconds": round(wall, 1), "throughput_rps": round(len(results) / wall, 2),
        "status_codes": dict(Counter(str(r[2]) for r in results)),
        "unexpected": [{"kind": r[0], "case": r[1], "got": r[2], "expected": r[3]} for r in unexpected],
        "latency_ms": {k: {"n": len(v), "p50": pct(v, .5), "p95": pct(v, .95), "max": round(max(v)) if v else 0,
                           "mean": round(statistics.mean(v)) if v else 0} for k, v in lat.items()},
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    sys.exit(1 if unexpected else 0)


if __name__ == "__main__":
    main()
