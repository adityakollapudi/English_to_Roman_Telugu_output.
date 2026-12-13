"""Phase 7: check the per-client results against the expectations and against each other.

A case passes only if
  * every client returned what cases.json expects (success, or the expected failure kind / retryable flag),
  * for live successes, every client shows exactly the text the backend returned (reference.json),
  * all clients agree with each other (same kind, same user-facing message),
  * the case-specific checks hold (punctuation, digits, emoji, line breaks, script).

Usage: python integration/compare.py [results_dir]    (run_all.py calls it for you)
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLIENTS = ("chrome", "windows", "android")
TELUGU = re.compile(r"[\u0C00-\u0C7F]")


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _emoji(text: str) -> list[str]:
    return [ch for ch in text if ord(ch) >= 0x1F000]


def content_checks(text: str, te: str | None, ro: str | None, checks: dict, output_format: str,
                   reference: dict) -> list[str]:
    """Problems with a successful translation, as short sentences."""
    problems: list[str] = []
    if output_format != "roman" and not (te and TELUGU.search(te)):
        problems.append("Telugu output has no Telugu script")
    if output_format != "telugu" and ro and TELUGU.search(ro):
        problems.append("Roman output contains Telugu script")
    outputs = [o for o in (te, ro) if o is not None]
    if "ends_with" in checks:
        for o in outputs:
            if not o.rstrip().endswith(checks["ends_with"]):
                problems.append(f"output does not end with {checks['ends_with']!r}")
                break
    if checks.get("digits_preserved"):
        # Times, dates, amounts (10 and up) must survive as digits. Single digits may become words
        # ("3 people" -> ముగ్గురు), which is natural Telugu; the native review judges those.
        for d in re.findall(r"\d{2,}", text):
            if any(d not in o for o in outputs):
                problems.append(f"number {d} not kept")
    for s in checks.get("telugu_contains", []):
        if not te or s not in te:
            problems.append(f"Telugu output lost {s!r}")
    if checks.get("same_line_count"):
        if any(o.count("\n") != text.count("\n") for o in outputs):
            problems.append("line breaks not kept")
    if checks.get("emoji_preserved"):
        for e in _emoji(text):
            if any(e not in o for o in outputs):
                problems.append(f"emoji {e} not kept")
    if checks.get("telugu_only") and (not te or ro is not None):
        problems.append("expected Telugu only")
    if checks.get("roman_only") and (not ro or te is not None):
        problems.append("expected Roman only")
    other = checks.get("differs_from")
    if other:
        other_te = (reference.get(other) or {}).get("body", {}).get("telugu")
        if other_te is not None and other_te == te:
            problems.append(f"same output as {other} (tone had no effect)")
    return problems


def compare(results_dir: Path) -> tuple[str, int]:
    spec = {c["id"]: c for c in _load(HERE / "cases.json")["cases"]}
    resolved = {c["id"]: c for c in _load(results_dir / "resolved_cases.json")}
    reference = _load(results_dir / "reference.json")
    clients = {}
    for name in CLIENTS:
        path = results_dir / f"{name}.json"
        clients[name] = {r["id"]: r for r in _load(path)["results"]} if path.exists() else None

    rows, failures, samples = [], [], []
    for case_id, case in resolved.items():
        exp = spec[case_id]["expect"]
        problems: list[str] = []
        got = {}
        for name in CLIENTS:
            if clients[name] is None:
                problems.append(f"{name}: no results file")
                continue
            r = clients[name].get(case_id)
            if r is None:
                problems.append(f"{name}: case missing")
                continue
            got[name] = r
            if r["ok"] != exp["ok"]:
                what = "success" if r["ok"] else f"{r.get('kind')} ({r.get('message')})"
                problems.append(f"{name}: got {what}")
                continue
            if not exp["ok"]:
                if r["kind"] != exp["kind"]:
                    problems.append(f"{name}: kind {r['kind']}, expected {exp['kind']}")
                if r["retryable"] != exp["retryable"]:
                    problems.append(f"{name}: retryable={r['retryable']}")
                if "retry_after" in exp and r.get("retry_after") != exp["retry_after"]:
                    problems.append(f"{name}: retry_after={r.get('retry_after')}")
            elif case["op"] == "translate" and case["server"] == "live":
                ref = reference.get(case_id, {}).get("body") or {}
                if (r.get("telugu"), r.get("roman_telugu")) != (ref.get("telugu"), ref.get("roman_telugu")):
                    problems.append(f"{name}: text differs from the backend's response")

        # All clients must agree with each other.
        if len(got) == len(CLIENTS):
            if not exp["ok"]:
                msgs = {r.get("message") for r in got.values()}
                if len(msgs) > 1:
                    problems.append("messages differ: " + " | ".join(f"{n}={got[n].get('message')!r}" for n in got))
            elif case["op"] == "translate":
                outs = {(r.get("telugu"), r.get("roman_telugu")) for r in got.values()}
                if len(outs) > 1:
                    problems.append("clients show different text")

        # Content checks on the backend's own answer (identical for every client when the above passed).
        if exp["ok"] and case["op"] == "translate" and case["server"] == "live":
            ref = reference.get(case_id, {})
            body = ref.get("body") or {}
            if ref.get("status") != 200:
                problems.append(f"backend returned HTTP {ref.get('status')}")
            else:
                problems += content_checks(case["text"], body.get("telugu"), body.get("roman_telugu"),
                                           exp.get("checks", {}), case["output_format"], reference)
                samples.append((case_id, spec[case_id].get("category", ""), case["text"],
                                body.get("telugu"), body.get("roman_telugu"), case["tone"]))

        def cell(name: str) -> str:
            r = got.get(name)
            if r is None:
                return "–"
            return f"ok, {r['ms']} ms" if r["ok"] else f"{r['kind']}, {r['ms']} ms"

        expected = "success" if exp["ok"] else exp["kind"]
        status = "PASS" if not problems else "FAIL"
        rows.append(f"| {case_id} | {spec[case_id].get('category', case['op'])} | {expected} | "
                    + " | ".join(cell(n) for n in CLIENTS) + f" | {status} |")
        if problems:
            failures.append((case_id, problems))

    # Response time: live translations that succeeded.
    live_ok = [cid for cid, c in resolved.items()
               if c["server"] == "live" and c["op"] == "translate" and spec[cid]["expect"]["ok"]]
    timing = []
    for name in ("reference", *CLIENTS):
        if name == "reference":
            ms = [reference[c]["ms"] for c in live_ok if c in reference]
        else:
            ms = [clients[name][c]["ms"] for c in live_ok if clients[name] and c in clients[name]]
        if ms:
            ms.sort()
            p95 = ms[min(len(ms) - 1, round(0.95 * (len(ms) - 1)))]
            timing.append(f"| {name} | {len(ms)} | {statistics.median(ms):.0f} | {p95} | {max(ms)} |")

    total = len(rows)
    lines = [
        "# Phase 7 cross-client integration report",
        "",
        f"**{total - len(failures)} / {total} cases passed** across Chrome extension, Windows app and Android keyboard "
        "(each through its own real API client).",
        "",
        "## Cases",
        "",
        "| Case | Category | Expected | Chrome | Windows | Android | Result |",
        "|---|---|---|---|---|---|---|",
        *rows,
        "",
    ]
    if failures:
        lines += ["## Failures", ""]
        for cid, probs in failures:
            lines.append(f"- **{cid}**: " + "; ".join(probs))
        lines.append("")
    lines += [
        "## Response time (live translations, ms)",
        "",
        "`reference` is a direct HTTP call with no client code, for comparison. The backend runs on this PC's CPU.",
        "",
        "| Caller | Requests | Median | p95 | Max |",
        "|---|---|---|---|---|",
        *timing,
        "",
        "## Output shown to the user (identical in all three clients)",
        "",
        "Quality is judged by the native-speaker review (docs/evaluation.md), not by this report.",
        "",
        "| Case | Tone | English | Telugu | Roman Telugu |",
        "|---|---|---|---|---|",
    ]
    for cid, _cat, text, te, ro, tone in samples:
        esc = lambda s: (s or "–").replace("|", "\\|").replace("\n", "<br>")  # noqa: E731
        lines.append(f"| {cid} | {tone} | {esc(text)} | {esc(te)} | {esc(ro)} |")
    return "\n".join(lines) + "\n", len(failures)


def main() -> int:
    results_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "results"
    report, failed = compare(results_dir)
    (results_dir / "report.md").write_text(report, encoding="utf-8")
    print(report.splitlines()[2])
    print(f"report: {results_dir / 'report.md'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
