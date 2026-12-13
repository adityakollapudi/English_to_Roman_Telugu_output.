# Phase 3 – Pipeline evaluation

Date: 2026-12-12 · Engines: IndicTrans2 en-indic dist-200M (pinned `2cfd0a20`) + IndicXlit indic-en v1.0
Hardware: dev laptop, Intel i5-1335U, CPU only, fp32, 4 threads.

## 1. What was evaluated

| Artifact | Purpose |
|---|---|
| `shared/test-data/eval/eval_set_v1.jsonl` | 71 chat messages in 12 categories (simple, casual, formal, question, long, punctuation, numbers/dates, mixed English+Telugu, abbreviations, emoji, names/places, edge) with machine-checkable expectations |
| `backend/scripts/run_eval.py` | runs the full pipeline (in-process or via `--api`), automatic checks, latency, review sheet |
| `backend/scripts/load_test.py` | concurrent API reliability test incl. malformed / oversized requests |
| `backend/scripts/score_review.py` | scores native-speaker reviews, PASS/NEEDS WORK against thresholds |
| `shared/test-data/eval/REVIEW_GUIDE.md` | instructions + scales for reviewers |
| `shared/test-data/api-fixtures/` | 13 response fixtures + network-failure rules for client tests |

Automatic checks: Telugu present · numbers/URLs/emails/emoji preserved in both outputs ·
end punctuation (incl. `!!`, `???`) · user's own Telugu unchanged · line breaks kept ·
casual has no respectful pronoun/verb · formal has no నువ్వు · "they/Dr. Rao" sentences
not made familiar · Roman output has no Telugu or corrupted characters · no repetition
loops · sane length ratio. **These catch mechanical failures, not meaning.** Meaning is
judged by native speakers (section 5).

## 2. Results

| Run | Checks passed | p50 | p95 | max |
|---|---|---|---|---|
| `runs/baseline` (Phase 2 pipeline) | 69/71 (97%)* | 1.49 s | 3.56 s | **38.6 s** |
| `runs/v1-fixed` (in-process, after fixes) | **71/71** | 0.72 s | 1.65 s | 2.6 s |
| `runs/v1-api` (through HTTP API) | **71/71** | 1.30 s | 2.96 s | 3.4 s |

\* The baseline also had defects the first version of the checks did not yet detect
(repetition loop, mixed-input hallucination); they were found by manual inspection
and turned into checks.

Load test (`runs/v1-fixed/load_test.json`): 66 requests, 4 concurrent clients, mix of
valid / transliterate / malformed / oversized → **0 unexpected responses, 0 × 5xx**,
correct 413 and 422 envelopes. Translation p50 2.7 s under 4-way concurrency
(requests queue behind one CPU model); ≈1.5 translations/s on this laptop.

## 3. Defects found and fixed

| # | Input | Before | Fix |
|---|---|---|---|
| 1 | `నేను వస్తాను, wait for me` | Telugu part re-"translated" → **"I love you"** (hallucination) | clauses containing Telugu are kept as typed (`text_processing.split_pieces`) |
| 2 | `Happy birthday 🎂 have a great day` | output looped `హ్యాపీ బర్త్ డే ×10`, 19 s | inner emoji = separator; output capped at 3× input tokens |
| 3 | `12345` | 38 s | text without letters is not sent to the model |
| 4 | `Dr. Rao will see you at 10 a.m.` | split after "Dr."; casual rule made Rao's verb familiar (కలుస్తావు) | abbreviation-aware sentence split; casual verb change only when "you" is the grammatical subject |
| 5 | `The flight … 06:45.` | Roman `0\1hha45` (normaliser turned `:` into visarga) | normalise Telugu words only |
| 6 | `Great job!! 🎉🎉` | emoji dropped, invented word added | emoji removed before, re-attached after |
| 7 | `btw…`, `u r`, `pls` | `బి. టి. డబ్ల్యు.` | conservative chat-abbreviation expansion (`btw`→"also": "by the way" was rendered word for word) |
| 8 | `7:30`, `₹500`, `???`, `Thank you` | `7.30`, `₹ 500`, `?`, `ధన్యవాదాలు.` | restored from the source |
| 9 | `Where are you going?` (casual) | model drops మీరు → rule never fired | English sentence used as a "you" hint |

All fixes have unit tests (`tests/test_text_processing.py`, `tests/test_tone.py`).

## 4. Known limitations (not fixed, by decision)

- **Romanised Telugu input** (`nenu vastanu`) is mistranslated. The product expects
  English input. A future option is a "Telugu in English letters" mode using IndicXlit en→te.
- **A clause mixing Telugu and English** (`అమ్మ said dinner is ready.`) is returned as typed,
  to avoid hallucination (#1).
- **Roman spelling style**: IndicXlit writes long vowels doubled (`Neenu`, `eee`, `Mea`)
  and English loanwords oddly (`coll`, `Hoy`, `Whatsup`). Native-speaker review will show
  whether a chat-style post-processing step is needed.
- **Literal idioms**: "have a great day" → `ఒక గొప్ప రోజు ఉండు`; dates like "by 15/08"
  can be read as "via". Judged in review.
- **Casual tone** is rule-based (tone.py). Imperatives beyond a fixed list use the
  regular ‑ండి → ‑ు rule.
- **Latency**: 1–3 s per message on this laptop CPU. Phase 8 evaluates CTranslate2 / GPU.
  int8 dynamic quantisation was tested: ~20 % faster, changed wording in 4/6 sentences → not used.

## 5. Native-speaker review (pending – needs people)

1. Send `shared/test-data/eval/runs/v1-api/review.csv` and `REVIEW_GUIDE.md` to at least
   **2–3 native Telugu speakers** (ideally different regions: Telangana / Andhra).
2. Each returns `review_<name>.csv`; put them next to `review.csv`.
3. Score and keep their corrections as reference translations:
   ```powershell
   cd backend
   .\.venv\Scripts\python scripts\score_review.py ..\shared\test-data\eval\runs\v1-api\review_*.csv --references-out ..\shared\test-data\eval\references_v1.jsonl
   ```
4. Decision rule (thresholds in `score_review.py`): mean adequacy ≥ 4.0, fluency ≥ 3.5,
   Roman readability ≥ 3.5, tone correct ≥ 90 %, overall and per category.
   - PASS → no model change; proceed with clients.
   - A **consistent** failure in one area → targeted fix first (rules, Roman post-processing,
     the 1B model); fine-tuning only if those don't solve it.

Results: _not yet available_. No translation in this project has been reviewed by a
native speaker so far.

## 6. How to re-run

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest                                                    # fast unit tests
$env:RUN_MODEL_TESTS="1"; pytest tests\test_models_integration.py   # real models
python scripts\run_eval.py                                # in-process evaluation
python scripts\run_eval.py --api http://127.0.0.1:8000    # through the API (server running)
python scripts\load_test.py --clients 4 --requests 60     # reliability
```
