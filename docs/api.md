# API v1

Machine-readable contract: [`shared/api-contracts/openapi.json`](../shared/api-contracts/openapi.json)
(regenerate after any schema change — see bottom).

All errors use one envelope:

```json
{ "error": { "code": "validation_error", "message": "…", "details": [ { "field": "text", "message": "…" } ] } }
```

| Status | code | When |
|---|---|---|
| 413 | `request_too_large` | body > `MAX_REQUEST_BYTES` |
| 422 | `validation_error` | empty / too long / punctuation-only text, unknown fields or enum values, bad JSON |
| 501 | `mock_no_match` | only with `*_ENGINE=mock`: no fixture for the text |
| 503 | `engine_unavailable` | model not loaded (see `/health` → `engines.*.error`) |
| 500 | `internal_error` | unexpected failure (details only in server log) |

Every response has `X-Request-ID` and `X-Process-Time-Ms` headers.

## GET /health
```json
{ "status": "ok", "version": "0.1.0", "environment": "development",
  "engines": { "translation": {"name":"mock","ready":true}, "transliteration": {"name":"mock","ready":true} } }
```

## POST /api/v1/translate
Request (`target_language`, `output_format`, `tone` optional; defaults shown):
```json
{ "text": "Where are you going?", "target_language": "te", "output_format": "both", "tone": "casual" }
```
- `output_format`: `telugu` | `roman` | `both`
- `tone`: `casual` | `formal`

Response:
```json
{ "original": "Where are you going?",
  "telugu": "నువ్వు ఎక్కడికి వెళ్తున్నావు?",
  "roman_telugu": "Nuvvu ekkadiki veltunnavu?",
  "tone": "casual", "output_format": "both",
  "engine": { "translation": "mock", "transliteration": "mock" } }
```
`telugu` / `roman_telugu` are `null` when not requested. `original` is the normalised input.

## POST /api/v1/transliterate
```json
{ "text": "నువ్వు ఎక్కడికి వెళ్తున్నావు?", "source_language": "te" }
```
→ `{ "original": "…", "roman_telugu": "Nuvvu ekkadiki veltunnavu?", "engine": {"translation": null, "transliteration": "mock"} }`

## GET /api/v1/settings
Server capabilities, defaults, limits and (in mock mode) `mock_examples`. Clients
should read `limits.max_text_length` instead of hard-coding it.

## Access keys, limits and errors (Phase 8)

| Status | `error.code` | When | Headers |
|---|---|---|---|
| 401 | `unauthorized` | the server has `ACCESS_KEY_HASHES` and the request has no valid `Authorization: Bearer <key>` (all `/api/v1/*`) | `WWW-Authenticate: Bearer` |
| 429 | `rate_limited` | more than `RATE_LIMIT_PER_MINUTE` translate/transliterate calls in 60 s, per key (or per IP without keys) | `Retry-After: <s>` |
| 503 | `busy` | more than `MAX_PENDING_TRANSLATIONS` requests already waiting for the model | `Retry-After: 5` |

`GET /health` never needs a key and includes `"auth_required": true|false`. Every response carries
`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options` and `Cache-Control: no-store` (on API
paths). In production it also carries `Strict-Transport-Security`, and `/docs` and `/openapi.json` are off.

## Regenerating the contract
```powershell
cd backend
.\.venv\Scripts\python -c "import json; from app.main import app; open('../shared/api-contracts/openapi.json','w',encoding='utf-8').write(json.dumps(app.openapi(), ensure_ascii=False, indent=2))"
```
