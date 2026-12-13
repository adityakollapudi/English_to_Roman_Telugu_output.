# TeluguConnect – Architecture

## 1. System overview

```
 ┌────────────────────┐   ┌──────────────────────┐   ┌─────────────────────┐
 │ Android keyboard   │   │ Chrome extension     │   │ Windows desktop app │
 │ (IME + overlay)    │   │ (WhatsApp Web)       │   │ (PySide6 + tray)    │
 │ OkHttp/Retrofit    │   │ background SW fetch  │   │ httpx client        │
 └─────────┬──────────┘   └──────────┬───────────┘   └──────────┬──────────┘
           │   HTTPS + JSON (same contract: shared/api-contracts/openapi.json)
           └──────────────────────────┼──────────────────────────┘
                                      ▼
                    ┌──────────────────────────────────┐
                    │ FastAPI backend (/api/v1)        │
                    │  middleware: size limit, CORS,   │
                    │  request-id + metadata logging   │
                    │  routes → TranslationPipeline    │
                    └───────┬─────────────────┬────────┘
                            ▼                 ▼
                 ┌──────────────────┐ ┌───────────────────┐
                 │ TranslationEngine│ │TransliterationEng.│
                 │ IndicTrans2      │ │ IndicXlit         │
                 │ (en → te)        │ │ (te → Latin)      │
                 └──────────────────┘ └───────────────────┘
```

* Every client only **calls the backend**; no client ships models or secrets.
* The Chrome extension sends requests from its **background service worker**, not
  the WhatsApp page, so the page never sees the backend URL/credentials and CORS stays tight.
* Android and Windows are native HTTP clients (CORS does not apply to them).

## 2. Request flow (`POST /api/v1/translate`)

1. Client sends `{text, target_language, output_format, tone}`.
2. Middleware rejects bodies over `MAX_REQUEST_BYTES` (413).
3. Pydantic validates fields; text is normalised (NFC, control chars removed,
   whitespace collapsed) and must be 1..`MAX_TEXT_LENGTH` chars (422 otherwise).
4. `TranslationPipeline`:
   1. `TranslationEngine.translate(text, tone)` → Telugu script
   2. if roman needed: `TransliterationEngine.to_roman(telugu)` → Roman Telugu
5. Response returns only the requested outputs plus which engines produced them.
6. Logs contain method, path, status, latency, request id — **never message text**.

## 3. Engine abstraction

`app/services/engines/base.py` defines two interfaces. Phase 1 ships clearly
labelled **mock** engines (a tiny fixed phrase table) so clients can be built against
the real contract. Phase 2 adds `indictrans2` and `indicxlit` engines and switches
via `TRANSLATION_ENGINE` / `TRANSLITERATION_ENGINE` env vars. The mock never invents
translations: unknown text returns `501 mock_no_match`.

## 4. Models (Phase 2)

| Engine | Model | Size | Runtime | Notes |
|---|---|---|---|---|
| `indictrans2` | `ai4bharat/indictrans2-en-indic-dist-200M` @ pinned commit | ~0.9 GB, ~1.5 GB RAM | `transformers` + `IndicTransToolkit` | gated on HF, `trust_remote_code` → revision pinned |
| `indicxlit` | official `ai4bharat/IndicXlit` indic→en v1.0 | 45 MB (11M params) | **plain PyTorch** (`app/services/transliteration.py`) | MIT |

Why IndicXlit runs without fairseq: the official package requires `fairseq`, which
has no Windows or Python ≥3.9 builds. The checkpoint is a standard fairseq Transformer
(6+6 layers, d=256, pre-norm, GELU, embedding LayerNorm), so we re-implement only
inference and convert the weights once to safetensors (`scripts/convert_indicxlit.py`,
using an allow-listed unpickler). Preprocessing matches the official code
(`__te__` + characters, Indic punctuation and digits mapped to Latin, beam 4, indicnlp
normaliser). The official optional English-dictionary "rescore" step is skipped.

Long messages: text is split into paragraphs (newlines) and sentences, translated
as one batch, then re-joined, so line breaks are kept. Inference is serialised with a
lock per engine (CPU-bound, so this is no slower than running in parallel).

Measured on the dev laptop (i5-1335U, CPU only, fp32, 4 threads): model load ~12 s;
translation ~1–3 s per sentence (≈100 ms per output token); transliteration
0.2–0.4 s per message (repeated words cached). Beam size barely changes latency
here. int8 dynamic quantisation was ~20% faster but changed wording in 4 of 6
test sentences, so it is not used. A larger speed-up (CTranslate2 export, which
AI4Bharat supports, or a GPU) is evaluated in Phase 8.

Hosting: a 1 GB VPS cannot run this. Minimum realistic CPU host for the 200M model
is 4 GB RAM. The 1B model needs ≥8 GB RAM or a GPU. To be decided in Phase 8.

## 5. Tone (casual vs formal)

IndicTrans2 has no tone control and normally produces the respectful మీరు form.
`formal` returns the model output unchanged. `casual` applies `app/services/tone.py`:
second-person pronouns become singular (మీరు→నువ్వు, మీకు→నీకు, మీ→నీ…), and the
final verb (‑ారు→‑ావు, ‑ారా→‑ావా) changes **only in clauses whose subject is మీరు**,
so "they" sentences (వాళ్ళు వెళ్తున్నారు) are left alone. Imperatives (రండి→రా) are not
handled. This is rule-based and must be validated by native speakers in Phase 3.
Fine-tuning is considered only if that evaluation shows a consistent problem.

## 6. Security & privacy (expanded in Phase 8)

* HTTPS termination at a reverse proxy (Caddy/Nginx) in production.
* API key per client build + rate limiting (Phase 8).
* No history by default; optional opt-in history with PostgreSQL later.
* Request size and text length limits enforced server-side.
