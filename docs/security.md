# Phase 8 – Security and performance

## What could go wrong and what stops it

| Risk | Protection | Where | Tested by |
|---|---|---|---|
| Strangers use your server (CPU cost, abuse) | optional **access keys**: `Authorization: Bearer <key>` on every `/api/v1/*` call; only SHA-256 hashes on the server; constant-time comparison | `backend/app/security.py` | `test_security.py`, production-mode run |
| Secrets in the apps | no key or token is built into any app. Each person types their own key, and it is checked against the server before it is saved | all clients | client unit tests |
| Key stolen from a device | stored encrypted: Windows **DPAPI** (your Windows account), Android **Keystore** AES-GCM, Chrome `storage.local` (never synced) | `settings.py`, `KeyVault.kt`, `settings.ts` | `test_settings.py`, `PrivacyTest.kt`, `privacy.test.ts` |
| Flooding / scripts | **rate limit** per key (or per IP when keys are off), sliding 60 s window, 429 + `Retry-After` | `security.py`; Caddy sets the real client IP | `test_security.py`, production-mode run; through Caddy a fake `X-Forwarded-For` does not dodge the limit |
| Bursts make everyone time out | **busy guard**: at most `MAX_PENDING_TRANSLATIONS` wait for the model; the rest get 503 "busy" at once | `security.py` | burst test (below) |
| Huge requests | 16 KB body limit in the app; 32 KB in Caddy; 2000-character text limit | `middleware.py`, Caddyfile | `test_translate.py`, integration `body-too-large` |
| Eavesdropping | **HTTPS** via Caddy (automatic certificates) + HSTS. Release apps refuse plain http, which is allowed only for localhost/LAN development | Caddyfile, URL rules in every app | URL rule tests in every app |
| Browser-based attacks | CORS allow-list (production refuses `*`); `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, CSP `default-src 'none'`, `Cache-Control: no-store` | `main.py`, `security.py` | `test_security.py`, `test_system.py` |
| Information leaks | production hides Swagger/OpenAPI and engine error details; no `Server` header; generic 500 messages | `main.py`, `health.py` | `test_security.py` |
| Unsafe deployment config | server **refuses to start** in production with CORS `*`, mock engines or DEBUG logging; warns when no keys are set | `check_production()` | `test_security.py` |
| Logs leaking messages | logs hold path, status and time only: never text, keys or client IPs (Caddy's access log is off) | `middleware.py`, `security.py` | `test_keys_and_ips_never_logged`, log review |
| Container breakout / tampering | non-root user, read-only filesystem, all capabilities dropped, `no-new-privileges`, 3 GB memory cap; systemd unit hardened the same way | Dockerfile, compose, `.service` | verified in Docker Desktop: uid 10001, read-only `/srv` and `/models`, caps dropped (systemd unit not run) |

### Access keys: how to use them

1. `cd backend; .\.venv\Scripts\python scripts\make_access_key.py` prints a key and its hash.
2. Put the **hash** into `ACCESS_KEY_HASHES` on the server (comma-separated, one per person), then restart.
3. Give the **key** to the person. They paste it into their app's settings and press Test & save.
4. To revoke one person, delete their hash and restart. Nobody else is affected.

`/health` stays open (it carries no data) and reports `auth_required: true`, so the apps can say "this
server needs an access key" instead of a generic error.

### The privacy rules still hold

Phase 8 adds no new data collection. The rate limiter keeps a caller id (key hash, or IP when keys are
off) and request times **in memory only**, for 60 seconds, and never logs them. It is cleared on restart.
Translation results are not cached, because a cache would be a translation history.

## Performance (measured)

Development laptop, CPU only, production model settings. Run them yourself with the server on port 8000:

```powershell
cd backend
.\.venv\Scripts\python scripts\load_test.py --clients 4 --requests 60    # mixed load
.\.venv\Scripts\python scripts\load_test.py --burst 20                   # everyone at once
```

| Test | Result |
|---|---|
| Mixed load (66 requests, 4 at a time) | 0 unexpected responses; 1.4 requests/s; translation p50 4.6 s *while queued behind 3 others*, max 5.9 s |
| Burst of 8 | all 8 translated; slowest 10.4 s |
| Burst of 20 | 8 translated (slowest 12.9 s), 12 answered "busy" within 34 ms |
| Burst of 40 | 8 translated (slowest 11.1 s), 32 answered "busy" within 57 ms |
| Memory | 1.2 GB at rest, 1.4 GB peak in use |

Before Phase 8, a burst of 40 would have queued every request. The last one would wait about 40 × 1.3 s,
roughly 50 s, so most apps would have hit their 15 s timeout while the server kept working on answers
nobody would see. That figure is estimated from the measured throughput and was not run.

The 12.9 s worst case with 8 waiting is too close to 15 s, so the default is now **6**. Rule of thumb:
`MAX_PENDING_TRANSLATIONS ≈ 10 s ÷ median translation time on your server`.

Optional speed settings, each a quality trade-off:
- `INDICTRANS2_NUM_BEAMS=5` → 2–3 is faster but slightly worse.
- `TORCH_NUM_THREADS` → match the vCPU count.

Neither was changed. Change them only after the native-speaker review confirms quality holds.
