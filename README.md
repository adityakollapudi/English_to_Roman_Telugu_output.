# TeluguConnect

English → Telugu translation (native script **and** Roman Telugu) for WhatsApp users,
delivered through three clients that share one AI backend:

| Client | Tech | Status |
|---|---|---|
| Shared backend | Python 3.11 · FastAPI · IndicTrans2 · IndicXlit | **Phase 3 – pipeline evaluated (native review pending)** |
| Chrome extension (WhatsApp Web) | React · TypeScript · Manifest V3 | **Phase 4 – done (manual WhatsApp check passed)** |
| Windows desktop | Python · PySide6 | **Phase 5 – done (real-desktop check passed)** |
| Android keyboard + selection menu | Kotlin · InputMethodService · PROCESS_TEXT | **Phase 6 – built and tested on emulator (real-phone WhatsApp check pending)** |

```
English text ──► Backend /api/v1/translate ──► IndicTrans2 (en→te) ──► IndicXlit (te→Latin) ──► both outputs
```

**Phase 7 – integration:** `py integration\run_all.py --suites` runs every platform's tests, then sends 35 shared
cases through the real API client of all three apps and checks they show identical results.

**Phase 8 – security, performance, deployment:**
- optional per-person access keys, rate limiting, a busy guard against bursts, security headers, and safe-production checks
- Docker + Caddy (automatic HTTPS) or systemd deployment, sized from measured memory (4 GB RAM minimum)
- release builds for all three apps

See [docs/deployment.md](docs/deployment.md).

## Privacy principles
- Only text the user explicitly submits for translation leaves the device.
- No conversation reading, no keystroke monitoring, no auto-sending.
- No translation history stored by default; message text is never logged.
- No secrets in the apps: each person types their own access key; it is stored encrypted on the device.

## Quick start (backend)
See [docs/setup.md](docs/setup.md).

## Docs
- [Architecture](docs/architecture.md)
- [Setup](docs/setup.md)
- [API](docs/api.md)
- [Evaluation (Phase 3)](docs/evaluation.md)
- [Chrome extension (Phase 4)](docs/chrome-extension.md)
- [Windows app (Phase 5)](docs/windows-app.md)
- [Android keyboard (Phase 6)](docs/android.md)
- [Integration across all platforms (Phase 7)](docs/integration.md) · [last report](docs/integration-report.md)
- [Security & performance (Phase 8)](docs/security.md)
- [Deployment & release builds (Phase 8)](docs/deployment.md)
