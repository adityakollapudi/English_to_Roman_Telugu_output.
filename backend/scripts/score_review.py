"""Score native-speaker reviews of an evaluation run.

Usage (from backend/):
  python scripts/score_review.py ../shared/test-data/eval/runs/v1-fixed/review_*.csv
  python scripts/score_review.py <files...> --references-out ../shared/test-data/eval/references_v1.jsonl

Reads one or more filled review sheets (see shared/test-data/eval/REVIEW_GUIDE.md),
and reports:
  * mean adequacy / fluency / Roman readability, tone accuracy (overall and per category)
  * agreement between reviewers (items rated by >1 reviewer)
  * edit distance to reviewers' corrections (chrF++ of model output vs corrected text:
    100 = reviewer changed nothing)
  * the worst items, and a PASS/FAIL against the quality thresholds below

The thresholds implement the project rule "consider fine-tuning only if evaluation
identifies a consistent quality problem": a category failing them consistently is
the trigger to look at fine-tuning or a bigger model.
"""

import argparse
import csv
import glob
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

THRESHOLDS = {"adequacy": 4.0, "fluency": 3.5, "roman_readable": 3.5, "tone_ok_rate": 0.9}


def _num(value: str) -> float | None:
    try:
        v = float(str(value).strip())
        return v if 1 <= v <= 5 else None
    except ValueError:
        return None


def _yes_no(value: str) -> bool | None:
    v = str(value).strip().lower()
    return True if v in ("yes", "y", "1", "true", "అవును") else False if v in ("no", "n", "0", "false", "కాదు") else None


def load_reviews(paths: list[str]) -> list[dict]:
    rows = []
    for path in paths:
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                row["_file"] = Path(path).name
                row["reviewer"] = (row.get("reviewer") or "").strip() or Path(path).stem
                rows.append(row)
    return rows


def chrf(hypothesis: str, reference: str) -> float | None:
    try:
        from sacrebleu.metrics import CHRF
    except ImportError:
        return None
    return CHRF(word_order=2).sentence_score(hypothesis, [reference]).score


def score(rows: list[dict]) -> dict:
    metrics = defaultdict(lambda: defaultdict(list))  # category -> metric -> values
    per_item = defaultdict(list)
    edits_te, edits_ro = [], []

    for r in rows:
        cat = r.get("category", "?")
        a, f, ro, tone = (_num(r.get("adequacy_1to5")), _num(r.get("fluency_1to5")),
                          _num(r.get("roman_readable_1to5")), _yes_no(r.get("tone_ok_yes_no")))
        if a is None and f is None and ro is None and tone is None:
            continue  # not reviewed
        for name, value in (("adequacy", a), ("fluency", f), ("roman_readable", ro)):
            if value is not None:
                metrics[cat][name].append(value)
                metrics["ALL"][name].append(value)
        if tone is not None:
            metrics[cat]["tone_ok"].append(tone)
            metrics["ALL"]["tone_ok"].append(tone)
        per_item[r["id"]].append({"reviewer": r["reviewer"], "adequacy": a, "fluency": f,
                                  "english": r.get("english"), "telugu": r.get("telugu"), "comment": r.get("comment")})
        if (r.get("corrected_telugu") or "").strip() and r.get("telugu"):
            s = chrf(r["telugu"], r["corrected_telugu"].strip())
            if s is not None:
                edits_te.append(s)
        if (r.get("corrected_roman") or "").strip() and r.get("roman_telugu"):
            s = chrf(r["roman_telugu"], r["corrected_roman"].strip())
            if s is not None:
                edits_ro.append(s)

    def summarise(m: dict) -> dict:
        out = {k: round(statistics.mean(v), 2) for k, v in m.items() if v and k != "tone_ok"}
        if m.get("tone_ok"):
            out["tone_ok_rate"] = round(sum(m["tone_ok"]) / len(m["tone_ok"]), 3)
        out["ratings"] = max((len(v) for v in m.values()), default=0)
        return out

    by_category = {cat: summarise(m) for cat, m in sorted(metrics.items())}
    overall = by_category.pop("ALL", {})

    # Agreement: items with >= 2 reviewers, adequacy within 1 point.
    pairs = [[x["adequacy"] for x in v if x["adequacy"] is not None] for v in per_item.values()]
    multi = [p for p in pairs if len(p) >= 2]
    agreement = round(sum(max(p) - min(p) <= 1 for p in multi) / len(multi), 3) if multi else None

    def failing(summary: dict) -> list[str]:
        return [k for k, t in THRESHOLDS.items() if k in summary and summary[k] < t]

    worst = sorted(
        ((statistics.mean([x["adequacy"] for x in v if x["adequacy"] is not None] or [5]), k, v[0])
         for k, v in per_item.items()),
        key=lambda t: t[0],
    )[:10]

    return {
        "reviewers": sorted({r["reviewer"] for r in rows}),
        "items_reviewed": len(per_item),
        "overall": overall,
        "overall_failing": failing(overall),
        "by_category": by_category,
        "categories_failing": {c: failing(s) for c, s in by_category.items() if failing(s)},
        "reviewer_agreement_adequacy_within_1": agreement,
        "chrf_vs_corrections": {
            "telugu": round(statistics.mean(edits_te), 1) if edits_te else None, "telugu_n": len(edits_te),
            "roman": round(statistics.mean(edits_ro), 1) if edits_ro else None, "roman_n": len(edits_ro),
        },
        "worst_items": [{"id": k, "mean_adequacy": round(s, 2), "english": x["english"], "telugu": x["telugu"],
                         "comment": x["comment"]} for s, k, x in worst if s < 4],
        "thresholds": THRESHOLDS,
        "verdict": "PASS" if overall and not failing(overall) else "NEEDS WORK",
    }


def write_references(rows: list[dict], path: str) -> int:
    """Corrections become reference translations for future regression runs."""
    refs = {}
    for r in rows:
        te = (r.get("corrected_telugu") or "").strip()
        if not te and (_num(r.get("adequacy_1to5")) == 5 and _num(r.get("fluency_1to5")) == 5):
            te = r.get("telugu") or ""  # rated perfect: the output itself is a valid reference
        if te:
            refs.setdefault(r["id"], {"id": r["id"], "english": r.get("english"), "tone": r.get("tone"),
                                      "references_te": [], "references_roman": []})
            if te not in refs[r["id"]]["references_te"]:
                refs[r["id"]]["references_te"].append(te)
            ro = (r.get("corrected_roman") or "").strip()
            if ro and ro not in refs[r["id"]]["references_roman"]:
                refs[r["id"]]["references_roman"].append(ro)
    with open(path, "w", encoding="utf-8") as f:
        for ref in refs.values():
            f.write(json.dumps(ref, ensure_ascii=False) + "\n")
    return len(refs)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--references-out")
    args = ap.parse_args()
    paths = [p for pattern in args.files for p in glob.glob(pattern)] or args.files
    rows = load_reviews(paths)
    result = score(rows)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.references_out:
        print(f"wrote {write_references(rows, args.references_out)} references to {args.references_out}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
