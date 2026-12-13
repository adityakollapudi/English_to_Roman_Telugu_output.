"""Tests for the evaluation tooling (no models needed)."""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import run_eval  # noqa: E402
import score_review  # noqa: E402

EVAL_SET = Path(__file__).resolve().parent.parent.parent / "shared" / "test-data" / "eval" / "eval_set_v1.jsonl"


def test_eval_set_is_valid():
    items = [json.loads(line) for line in EVAL_SET.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids)) >= 60
    required = {"simple", "casual", "formal", "question", "long", "punctuation",
                "numbers_dates", "mixed", "abbreviations", "emoji", "edge"}
    assert required <= {i["category"] for i in items}
    assert all(i["tone"] in ("casual", "formal") for i in items)


def test_checks_catch_lost_number_and_wrong_register():
    item = {"text": "Where are you at 7:30?", "tone": "casual",
            "checks": {"preserve": ["7:30"], "ends_with": "?", "second_person": True}}
    bad = {"telugu": "మీరు 7.30 కి ఎక్కడ ఉన్నారు?", "roman_telugu": "Meeru 7.30 ki ekkada unnaru?"}
    failed = run_eval.run_checks(item, bad)
    assert "lost_in_telugu:7:30" in failed
    assert "casual_has_respectful_pronoun" in failed
    assert "casual_has_respectful_verb" in failed
    good = {"telugu": "నువ్వు 7:30 కి ఎక్కడ ఉన్నావు?", "roman_telugu": "Nuvvu 7:30 ki ekkada unnavu?"}
    assert run_eval.run_checks(item, good) == []


def test_checks_catch_repetition_and_dirty_roman():
    item = {"text": "Happy birthday have a great day", "tone": "casual", "checks": {}}
    out = {"telugu": "హ్యాపీ బర్త్ డే " * 6, "roman_telugu": "0\\1hha45"}
    failed = run_eval.run_checks(item, out)
    assert "repetition_loop" in failed and "roman_not_clean" in failed


def _write_review(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=run_eval.REVIEW_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def test_score_review(tmp_path):
    base = {"category": "casual", "tone": "casual", "english": "How are you?", "telugu": "ఎలా ఉన్నావు?",
            "roman_telugu": "Ela unnavu?"}
    _write_review(tmp_path / "review_a.csv", [
        {**base, "id": "q1", "adequacy_1to5": "5", "fluency_1to5": "5", "tone_ok_yes_no": "yes",
         "roman_readable_1to5": "4", "reviewer": "A"},
        {**base, "id": "q2", "category": "formal", "adequacy_1to5": "2", "fluency_1to5": "3", "tone_ok_yes_no": "no",
         "roman_readable_1to5": "3", "corrected_telugu": "మీరు ఎలా ఉన్నారు?", "reviewer": "A"},
        {**base, "id": "q3"},  # not reviewed: ignored
    ])
    _write_review(tmp_path / "review_b.csv", [
        {**base, "id": "q1", "adequacy_1to5": "4", "fluency_1to5": "5", "tone_ok_yes_no": "yes",
         "roman_readable_1to5": "5", "reviewer": "B"},
    ])
    rows = score_review.load_reviews([str(tmp_path / "review_a.csv"), str(tmp_path / "review_b.csv")])
    result = score_review.score(rows)
    assert result["items_reviewed"] == 2
    assert {"A", "B"} <= set(result["reviewers"])
    assert result["overall"]["adequacy"] == round((5 + 2 + 4) / 3, 2)
    assert result["overall"]["tone_ok_rate"] == round(2 / 3, 3)
    assert result["reviewer_agreement_adequacy_within_1"] == 1.0
    assert "formal" in result["categories_failing"]
    assert result["chrf_vs_corrections"]["telugu_n"] == 1
    assert result["worst_items"][0]["id"] == "q2"

    # q1 was rated 5/5 by A (output becomes a reference); q2 was corrected.
    n = score_review.write_references(rows, str(tmp_path / "refs.jsonl"))
    refs = {r["id"]: r for r in map(json.loads, (tmp_path / "refs.jsonl").read_text(encoding="utf-8").splitlines())}
    assert n == 2
    assert refs["q1"]["references_te"] == ["ఎలా ఉన్నావు?"]
    assert refs["q2"]["references_te"] == ["మీరు ఎలా ఉన్నారు?"]


def test_success_fixtures_match_api_contract():
    """Client fixtures must stay valid against the real response models."""
    from app.api.schemas.translation import ErrorResponse, TranslateResponse

    folder = EVAL_SET.parent.parent / "api-fixtures"
    for path in folder.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if path.name.startswith("translate_200"):
            TranslateResponse.model_validate(data["body"])
        elif path.name.startswith("error_"):
            ErrorResponse.model_validate(data["body"])
        assert data["client_must"]
