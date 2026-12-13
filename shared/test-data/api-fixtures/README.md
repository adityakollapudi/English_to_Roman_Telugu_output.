# API response fixtures (for client tests)

Every client (Chrome extension, Windows app, Android keyboard) must behave the
same way for these responses. Each JSON file contains:

- `status`: HTTP status the fake server returns
- `headers`: optional extra headers
- `body`: JSON body, **or** `raw_body` (a string sent verbatim, for broken responses)
- `client_must`: the required user-visible behaviour

Clients load these in their unit tests (mock HTTP layer) in Phases 4–6.

## Network failures (no fixture file: simulate in the HTTP mock)

| Case | Simulate | Client must |
|---|---|---|
| Server down / connection refused | connection error | show "Can't reach TeluguConnect server" + Retry |
| DNS failure / offline | network error | show "You're offline" + Retry |
| Slow server | no response within **15 s** | cancel, show "Translation timed out" + Retry |
| TLS error (prod) | certificate error | show "Secure connection failed"; never fall back to HTTP |

## Rules that apply to every case
1. **Never insert** anything into WhatsApp unless the response was 200, valid JSON,
   and the requested output field is a non-empty string.
2. **Never auto-retry** a POST more than once, and never for 4xx.
3. **Never auto-send** a message, in any case.
4. Show `error.message` only for 422/413. For 5xx show a friendly generic text.
5. Keep the user's English text in the input after any error.

## Added in Phase 8

| Fixture | Client must |
|---|---|
| `error_401_unauthorized.json` | kind `unauthorized`: "Access key missing or wrong. Check Settings."; no Retry |
| `error_503_busy.json` | same as other 503s ("starting or unavailable", Retry); the server is protecting itself from a queue |

Access keys are optional (server setting `ACCESS_KEY_HASHES`). When set, clients send
`Authorization: Bearer <key>` on every `/api/v1/*` call. `/health` stays open and reports
`auth_required: true`, so "Test & save" can tell the user a key is needed. The key is typed
by the user, verified with `GET /api/v1/settings` before saving, and stored encrypted where the
platform allows it (Windows DPAPI, Android Keystore). In Chrome it is kept in `chrome.storage.local`,
which is never synced.
