"""Phase 3 pipeline evaluation.

Runs every item of an evaluation set through the full pipeline (English -> Telugu ->
Roman), applies automatic checks, measures latency, and writes:

  <out>/results.jsonl   one line per item: outputs, latency, failed checks
  <out>/summary.json    pass rates per check and category, latency percentiles
  <out>/review.csv      sheet for native-speaker review (opens in Excel with Telugu)

Usage (from backend/, venv active):
  python scripts/run_eval.py                       # in-process, engines from .env
  python scripts/run_eval.py --api http://127.0.0.1:8000   # through the live API
  python scripts/run_eval.py --set ../shared/test-data/eval/eval_set_v1.jsonl --out <dir>

Automatic checks catch mechanical failures (lost numbers, wrong register,
corrupted romanisation). They do NOT measure meaning: that is what the review
sheet and scripts/score_review.py are for.
"""

import argparse
import csv
import json
import re
import statistics
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

DEFAULT_SET = BACKEND.parent / "shared" / "test-data" / "eval" / "eval_set_v1.jsonl"
TELUGU = re.compile(r"[ఀ-౿]")
TELUGU_WORD = re.compile(r"[ఀ-౿‌‍]+")
EMOJI_TAIL = re.compile("[\\s\U0001F000-\U0001FAFF☀-➿️]+$")

REVIEW_COLUMNS = [
    "id", "category", "tone", "english", "telugu", "roman_telugu", "auto_issues",
    "adequacy_1to5", "fluency_1to5", "tone_ok_yes_no", "roman_readable_1to5",
    "corrected_telugu", "corrected_roman", "reviewer", "comment",
]


# --------------------------------------------------------------------------- running
def make_direct_runner():
    from app.config import get_settings
    from app.services.translation_service import build_pipeline

    settings = get_settings()
    pipeline = build_pipeline(settings)
    for engine in (pipeline.translator, pipeline.transliterator):
        if not engine.is_ready():
            sys.exit(f"{engine.name} not ready: {getattr(engine, 'load_error', '')}")
    engines = f"{pipeline.translator.name}+{pipeline.transliterator.name}"

    def run(text: str, tone: str) -> dict:
        r = pipeline.translate(text, tone, "both")
        return {"telugu": r.telugu, "roman_telugu": r.roman_telugu}

    return run, engines


def make_api_runner(base_url: str):
    import httpx

    client = httpx.Client(base_url=base_url, timeout=60)
    health = client.get("/health").json()
    if health.get("status") != "ok":
        sys.exit(f"API not ready: {health}")
    engines = "+".join(e["name"] for e in health["engines"].values())

    def run(text: str, tone: str) -> dict:
        resp = client.post("/api/v1/translate", json={"text": text, "tone": tone, "output_format": "both"})
        if resp.status_code != 200:
            return {"error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
        return resp.json()

    return run, engines


# --------------------------------------------------------------------------- checks
def _strip_tail(s: str) -> str:
    return EMOJI_TAIL.sub("", s)


def _clause_final_words(te: str) -> list[str]:
    finals = []
    for clause in re.split(r"[.?!,;:\n]+", te):
        words = TELUGU_WORD.findall(clause)
        if words:
            finals.append(words[-1])
    return finals


def _has_loop(words: list[str], times: int = 4) -> bool:
    """True if some 1-4 word sequence repeats `times` times in a row (model looping)."""
    for n in range(1, 5):
        for i in range(len(words) - n * times + 1):
            chunk = words[i: i + n]
            if all(words[i + k * n: i + (k + 1) * n] == chunk for k in range(times)):
                return True
    return False


def run_checks(item: dict, out: dict) -> list[str]:
    """Return the names of failed checks."""
    c = item.get("checks", {})
    if "error" in out:
        # Input with no letter/digit is rejected by the API's validation by design.
        return [] if c.get("api_rejects") and out["error"].startswith("HTTP 422") else ["request_failed"]
    te, ro, en = out.get("telugu") or "", out.get("roman_telugu") or "", item["text"]
    failed = []

    if not c.get("allow_no_telugu") and any(ch.isalpha() for ch in en) and not TELUGU.search(te):
        failed.append("no_telugu_output")
    if TELUGU.search(ro) or "\\" in ro:
        failed.append("roman_not_clean")
    for token in c.get("preserve", []):
        if token not in te:
            failed.append(f"lost_in_telugu:{token}")
        if token not in ro:
            failed.append(f"lost_in_roman:{token}")
    if "ends_with" in c:
        if not _strip_tail(te).endswith(c["ends_with"]):
            failed.append("end_punct_telugu")
        if not _strip_tail(ro).endswith(c["ends_with"]):
            failed.append("end_punct_roman")
    for token in c.get("keep_telugu", []):
        if token not in te:
            failed.append(f"user_telugu_changed:{token}")
    if "newlines" in c and (te.count("\n") != c["newlines"] or ro.count("\n") != c["newlines"]):
        failed.append("newlines_changed")
    if "min_sentences" in c and len(re.findall(r"[.?!]", te)) < c["min_sentences"]:
        failed.append("sentences_dropped")

    finals = _clause_final_words(te)
    if item["tone"] == "casual" and c.get("second_person"):
        if re.search(r"(^|\s)(మీరు|మీకు|మిమ్మల్ని)(\s|$|[?.!,])", te):
            failed.append("casual_has_respectful_pronoun")
        if finals and finals[-1].endswith(("ారు", "ారా", "ండి", "గలరా")):
            failed.append("casual_has_respectful_verb")
    if item["tone"] == "formal" and "నువ్వు" in te:
        failed.append("formal_has_familiar_pronoun")
    if c.get("not_second_person_verb") and any(w.endswith(("ావు", "ావా")) for w in finals):
        failed.append("third_person_made_familiar")

    if _has_loop(te.split()) and not _has_loop(en.lower().split(), times=3):
        failed.append("repetition_loop")

    letters = sum(ch.isalpha() for ch in en)
    if letters >= 12 and te:
        ratio = len(te) / len(en)
        if not 0.4 <= ratio <= 3.5:
            failed.append(f"length_ratio:{ratio:.2f}")
    return failed


# --------------------------------------------------------------------------- main
def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    k = (len(values) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=str(DEFAULT_SET))
    ap.add_argument("--api", help="base URL of a running backend; default: in-process")
    ap.add_argument("--out", help="output folder; default: shared/test-data/eval/runs/<timestamp>")
    args = ap.parse_args()

    items = [json.loads(line) for line in Path(args.set).read_text(encoding="utf-8").splitlines() if line.strip()]
    run, engines = make_api_runner(args.api) if args.api else make_direct_runner()
    out_dir = Path(args.out) if args.out else (
        Path(args.set).parent / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S")
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    run("Hello.", "casual")  # warm-up, not measured
    results = []
    for i, item in enumerate(items, 1):
        start = time.perf_counter()
        out = run(item["text"], item["tone"])
        latency_ms = (time.perf_counter() - start) * 1000
        failed = run_checks(item, out)
        results.append({**item, "telugu": out.get("telugu"), "roman_telugu": out.get("roman_telugu"),
                        "error": out.get("error"), "latency_ms": round(latency_ms), "failed": failed})
        mark = "ok  " if not failed else "FAIL"
        print(f"[{i:>3}/{len(items)}] {mark} {latency_ms:6.0f}ms {item['id']:<12} {', '.join(failed)}")

    # ---- write results
    with open(out_dir / "results.jsonl", "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    with open(out_dir / "review.csv", "w", encoding="utf-8-sig", newline="") as f:  # BOM: Excel shows Telugu
        w = csv.DictWriter(f, fieldnames=REVIEW_COLUMNS)
        w.writeheader()
        for r in results:
            w.writerow({"id": r["id"], "category": r["category"], "tone": r["tone"], "english": r["text"],
                        "telugu": r["telugu"] or "", "roman_telugu": r["roman_telugu"] or "",
                        "auto_issues": "; ".join(r["failed"])})

    by_cat = defaultdict(lambda: [0, 0])
    check_counts = defaultdict(int)
    for r in results:
        by_cat[r["category"]][0] += 1
        by_cat[r["category"]][1] += not r["failed"]
        for name in r["failed"]:
            check_counts[name.split(":")[0]] += 1
    lat = [r["latency_ms"] for r in results if not r["error"]]
    summary = {
        "eval_set": Path(args.set).name,
        "engines": engines,
        "mode": f"api {args.api}" if args.api else "in-process",
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "items": len(results),
        "passed_all_checks": sum(not r["failed"] for r in results),
        "pass_rate": round(sum(not r["failed"] for r in results) / len(results), 3),
        "by_category": {k: {"items": n, "passed": p} for k, (n, p) in sorted(by_cat.items())},
        "failed_checks": dict(sorted(check_counts.items(), key=lambda kv: -kv[1])),
        "latency_ms": {
            "p50": round(percentile(lat, 0.5)), "p95": round(percentile(lat, 0.95)),
            "max": round(max(lat)) if lat else 0, "mean": round(statistics.mean(lat)) if lat else 0,
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nWrote {out_dir}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
