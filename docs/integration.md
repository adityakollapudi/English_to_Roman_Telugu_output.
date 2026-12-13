# Phase 7 – Integration across all platforms

**Goal:** prove that the Chrome extension, the Windows app and the Android keyboard behave the
same way against the same backend. For the same input they must show the same Telugu and Roman text,
the same error kind, the same user-facing message and the same Retry behaviour.

## How it works

```
                       integration/run_all.py
                                 │
          ┌──────────────────────┼──────────────────────┐
          ▼                      ▼                      ▼
  resolved_cases.json     fault_server.py         backend :8000
  (37 cases)              (shared fixtures,       (IndicTrans2 + IndicXlit)
                           slow endpoint)
          │
          ├── reference: direct HTTP call, no client code ─────────► reference.json
          ├── chrome  : src/services/api.ts       (vite-node)  ─────► chrome.json
          ├── windows : teluguconnect_desktop/api.py (.venv)   ─────► windows.json
          └── android : api/ApiClient.kt          (Gradle JVM test) ► android.json
                                 │
                           compare.py ──► results/report.md
```

Each harness calls only **the client's own production API code**: the same function the popup, the
desktop window or the keyboard calls. No logic is copied into the harness. That means a mismatch
found here is a real difference between the apps.

| File | What it is |
|---|---|
| `integration/cases.json` | the 37 shared cases and what each must produce |
| `integration/fault_server.py` | local server that replays `shared/test-data/api-fixtures/*.json` and has a slow endpoint |
| `integration/compare.py` | checks results against expectations, against the backend and against each other |
| `integration/run_all.py` | runs everything; `--suites` also runs each platform's own tests |
| `chrome-extension/scripts/integration-harness.ts` | Chrome harness |
| `windows-app/scripts/integration_harness.py` | Windows harness |
| `android/app/src/test/.../IntegrationHarnessTest.kt` | Android harness (skipped in normal unit-test runs) |

## Run it

1. Start the backend (see [setup.md](setup.md)) and wait for `/health` to say `ok`:

```powershell
cd backend; .\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

2. In a second terminal, from the project root:

```powershell
py integration\run_all.py --suites
```

The script needs no extra installs. It uses what earlier phases set up: `backend\.venv`,
`windows-app\.venv`, `chrome-extension\node_modules` and the Android Gradle wrapper. `JAVA_HOME`
defaults to Android Studio's JBR.

Expected output (about 4–6 minutes with `--suites`, about 2 minutes without):

```
== Platform test suites
    PASS  67 passed, 14 skipped in …s
    PASS  Tests  46 passed (46)
    PASS  61 passed, 3 skipped in …s
    PASS  BUILD SUCCESSFUL in …s
== Backend
  http://127.0.0.1:8000 -> 200 ok (translation=indictrans2, transliteration=indicxlit)
  37 cases, fault server on http://127.0.0.1:<port>
== Reference (direct HTTP, no client code)
== Clients
  chrome: exit 0 …   windows: exit 0 …   android: exit 0 …
== Compare
  **37 / 37 cases passed** …
  report: …\integration\results\report.md
```

Exit code: 0 means everything passed, 1 means a case or suite failed (details are in
`results\report.md` and `results\*.log`), and 2 means the backend isn't reachable. Run a subset with
`--clients chrome,windows`.

## What is covered

The testing requirements in the project brief are mapped to tests below.

| Requirement | Where it is tested |
|---|---|
| Simple sentences | `simple-*` cases (all clients) + eval set |
| Casual / formal | `casual-*`, `formal-*`; `formal-where` must differ from `casual-where` |
| Questions | `question-*` (must end with `?`) |
| Long messages | `long-message` (5 sentences) |
| Punctuation | `punctuation` (`...`, `?!`, `,`, `!` kept) |
| Numbers and dates | `numbers-*`: 12, 1500 kept as digits (single digits may become words) |
| Mixed English + Telugu | `mixed-telugu`: the Telugu word must survive |
| Emoji / line breaks | `multiline-emoji` |
| Empty input | `empty-input`, `whitespace-input` → validation, no Retry |
| Limits | `too-many-chars` (2001 chars → validation), `body-too-large` (17 000 → too_large) |
| Network failures | `net-connection-refused` → network + Retry; `net-timeout` → timeout + Retry |
| Invalid API responses | `fx-*`: all 10 error/invalid fixtures + a Roman-only body when both were asked for |
| Not a TeluguConnect server | `health-not-teluguconnect` |
| Translation / transliteration quality | **native-speaker review** ([evaluation.md](evaluation.md)): still pending |
| Response time | timing table in the report |
| API reliability | every failure kind above, identical in all clients |
| Android keyboard behaviour | `android/scripts/emulator_check.py` (17 checks) + phone checklist ([android.md](android.md)) |
| Chrome extension compatibility | `npm run build; npx playwright test` (9 e2e) + WhatsApp Web checklist ([chrome-extension.md](chrome-extension.md)) |
| Windows clipboard and shortcut | `windows-app\scripts\desktop_check.py` + checklist ([windows-app.md](windows-app.md)) |

The UI-level checks (keyboard, extension, desktop) cannot run inside this cross-client run: they need
an emulator, a browser or a real desktop. Run them with the commands above.

## Manual end-to-end check (all three, same message)

Do this once with the backend reachable from all devices. Start it with `--host 0.0.0.0`; see
[android.md](android.md) for the firewall note. Send each message to yourself (for example to a
"Message yourself" chat):

| # | Type in English | Chrome (WhatsApp Web) | Windows (Ctrl+Alt+T) | Android keyboard |
|---|---|---|---|---|
| 1 | `Where are you going?` (casual) | same Telugu shown? ☐ | ☐ | ☐ |
| 2 | same, tone formal | ends in …రు? ☐ | ☐ | ☐ |
| 3 | `Meet me at 5 pm on 12 March` | 12 kept ☐ | ☐ | ☐ |
| 4 | `Happy birthday! 🎂` + new line + `See you tonight.` | 2 lines, emoji ☐ | ☐ | ☐ |
| 5 | Insert Roman instead of Telugu | Roman inserted ☐ | ☐ | ☐ |
| 6 | Stop the backend, translate | "Can't reach…" + Retry, English kept ☐ | ☐ | ☐ |
| 7 | After every insert | **nothing was sent** until you pressed Send ☐ | ☐ | ☐ |

All three should show identical text for 1–4. That's what the automated run already proves at the API
level; this checklist confirms that the UI inserts it unchanged.

## Findings from the Phase 7 run

- **35 / 35 cases passed**: identical text, error kinds, messages and Retry behaviour in all three clients.
- All platform suites passed: backend 67, Chrome 46 + 9 e2e, Windows 61, Android 24.
- Median translation time is about 1.1–1.3 s on a laptop CPU, with a maximum of 4.5 s.
- No rate limiting in the backend yet (Phase 8). Quality notes are passed to the native-speaker review.

Full report, with every output: [integration-report.md](integration-report.md).

**How to know the comparison can fail:** while building this, I edited one client's results by hand.
I changed one Telugu string, removed one case and altered one error message, and `compare.py` reported all three.

## Common errors

| Symptom | Cause | Fix |
|---|---|---|
| `backend not reachable` (exit 2) | backend not started, or a different port | start it; or `--backend http://host:port` |
| `chrome: no results file` | `node_modules` missing | `cd chrome-extension; npm ci` |
| `windows: no results file` | `.venv` missing | `cd windows-app; py -3.11 -m venv .venv; .\.venv\Scripts\pip install -r requirements-dev.txt` |
| `android: no results file`, `JAVA_HOME` error | no JDK | install Android Studio, or set `JAVA_HOME` to a JDK 17+ |
| Android harness "skipped" | ran without `-Ptc.cases` | use `run_all.py` (it passes them) |
| Many `text differs from the backend's response` | backend restarted with different settings between steps | re-run; don't change `.env` during a run |
| `net-timeout` fails with `network` | firewall/antivirus resets local connections | allow Python on loopback, re-run |
