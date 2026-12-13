# Phase 4 – Chrome extension (WhatsApp Web)

Manifest V3 · React 18 · TypeScript · Vite. Source: `chrome-extension/`.

## 1. What it does

- **తె button** on WhatsApp Web (bottom right), or <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>T</kbd>, opens a translator panel.
- Type English, press **Translate** (or <kbd>Ctrl</kbd>+<kbd>Enter</kbd>). You get Telugu script and Roman Telugu.
- **Insert** puts the chosen version into WhatsApp's message box. **You** press Enter to send.
- **Use WhatsApp draft** copies what you already typed in WhatsApp's box into the panel (only when clicked).
- **Toolbar popup**: the same translator with Copy buttons, usable on any site.
- **Settings**: server URL (tested before saving), default tone, which output the main Insert button uses, and whether to show the తె button.

## 2. Install (development)

Prerequisites: Node.js 20+ (tested with 24), Chrome 116+, the backend running (see [setup.md](setup.md)).

```powershell
cd chrome-extension
npm install
npm run build
```
Expected: `✓ built in …` twice, and a `dist/` folder containing `manifest.json`, `background.js` and `content.js`.

Then in Chrome:
1. Open `chrome://extensions`, turn on **Developer mode** (top right).
2. Click **Load unpacked** and pick `chrome-extension\dist`.
3. Pin TeluguConnect from the puzzle-piece menu. Click it: the popup should show **● Server ready**.
4. Open https://web.whatsapp.com, open a chat, and click **తె**.

After changing code, run `npm run build` again and click ↻ on the extension card. Also reload any open WhatsApp tabs.
`npm run dev` rebuilds the pages and background on save; the content script needs `npm run build`.

## 3. Architecture

```
WhatsApp tab                         Extension                          Backend
┌──────────────────────┐   message   ┌───────────────────────┐  HTTPS  ┌──────────────┐
│ content.js           │ ──────────► │ background.js (MV3 SW)│ ──────► │ /api/v1/...  │
│  shadow-DOM panel    │ ◄────────── │  only caller of API   │ ◄────── │              │
│  whatsapp.ts adapter │   result    └───────────────────────┘         └──────────────┘
└──────────────────────┘                ▲ popup / options pages use the same messages
```

| File | Role |
|---|---|
| `src/services/api.ts` | HTTP client: 15 s timeout, no automatic retries, strict response validation, maps every failure to a user message |
| `src/services/settings.ts` | settings in `chrome.storage.sync`; URL validation (https required unless local/LAN) |
| `src/background/index.ts` | handles messages, accepts them only from this extension, checks host permission |
| `src/content/whatsapp.ts` | **the only file that knows WhatsApp's markup**: finds the message box, reads the draft on click, inserts text |
| `src/content/index.tsx`, `Panel.tsx` | తె button and panel in a shadow root (WhatsApp CSS can't break it) |
| `src/ui/Translator.tsx` | shared form/results component (popup + panel) |

**Why the background makes the calls:** the WhatsApp page never learns the backend URL, and
the backend needs no CORS opening for `web.whatsapp.com`. Host permission is granted per
server: 127.0.0.1:8000 and localhost:8000 are built in, and any other URL is requested when you save it in Settings.

**How Insert works (never sends):**
1. A synthetic *paste* event, which WhatsApp's editor (Lexical) handles itself and keeps line breaks.
2. If nothing changed: `document.execCommand("insertText")`.
3. If still nothing: copy to clipboard and tell the user to press Ctrl+V.
Each step runs only if the previous one changed nothing, so text is never inserted twice. No
Enter key events are dispatched, and the Send button is never touched.

## 4. Privacy and security

| Requirement | How it's met | Enforced by |
|---|---|---|
| Don't read conversations | the adapter only queries the message-box element; no chat DOM access | `privacy.test.ts`, e2e checks the request bodies |
| Don't monitor typing | no MutationObserver, no document/window key listeners, no timers in the content script | `privacy.test.ts` |
| Send only submitted text | requests are made only on Translate; e2e asserts the request body is exactly the typed text | `extension.spec.ts` |
| Never auto-send | no KeyboardEvent creation, no `.click()`, no Send selectors anywhere | unit + e2e (`__sent`, `__enter` = 0) |
| No history | text lives only in React state; nothing is written to storage except settings | `privacy.test.ts` |
| Minimal permissions | `storage` only; content script on `web.whatsapp.com` only; backend hosts granted one by one | `privacy.test.ts` (manifest) |
| Secure transport | https required for non-local servers; no credentials/query strings in the URL | `settings.test.ts` |
| No secrets in client | the extension holds no API keys (backend auth comes in Phase 8 via per-user tokens) | n/a |
| CSP | `script-src 'self'`; no remote code, no eval | manifest |

## 5. Tests

```powershell
npm test                 # 46 unit tests (jsdom), no backend needed
npm run e2e:install      # once: Chromium for tests, into .playwright-browsers\
npm run build
npx playwright test extension   # 7 e2e tests; needs the backend on 127.0.0.1:8000
```

Unit tests: the API client against all 13 shared fixtures (`shared/test-data/api-fixtures`) plus
timeout, network-error and no-retry cases. Also URL validation, the WhatsApp adapter (paste path,
execCommand fallback, clipboard fallback, no chat, never sends), and static privacy guards.

E2E tests (real Chromium, real extension, real models; WhatsApp is replaced by a local stub page
served at `https://web.whatsapp.com/`): popup translation · translate → insert in the WhatsApp
stub (focus not stolen, request body = typed text only, nothing sent) · a Lexical-like editor
that handles paste (inserted exactly once) · Use draft · no chat open · server unreachable →
Retry → recovers · Escape / hide button / reject plain-http remote URL.

`npx playwright test screenshots` writes screenshots of the popup, panel and settings (light and dark).

### Why Playwright's browser lives in the project
Branded Chrome 137+ ignores `--load-extension`, so tests use Playwright's Chrome for Testing.
In the Claude desktop app, `%LOCALAPPDATA%` is virtualized and Chromium can't start from there
("side-by-side configuration is incorrect"), so `npm run e2e:install` puts it in
`chrome-extension\.playwright-browsers\` (gitignored).

## 6. Manual test on real WhatsApp Web (required, not automated)

The stub page has the same structure as WhatsApp's message box, but the real editor can only be
tested while logged in. Do this once per release, and again whenever WhatsApp changes its UI:

| # | Step | Expected |
|---|---|---|
| 1 | Open web.whatsapp.com, no chat selected, click తె, translate "Hello", click Insert | "Open a chat in WhatsApp first…" |
| 2 | Open a chat (ideally "Message yourself"), translate "Where are you going?", Insert Telugu | Telugu appears in the message box, **not sent** |
| 3 | Press Enter yourself | the message is sent normally |
| 4 | Type "Hi" in WhatsApp's box, then Insert a translation | `Hi <translation>` (one space) |
| 5 | Translate a two-line message, Insert | both lines in the box, still not sent |
| 6 | Type in the panel's box | letters go to the panel, not to WhatsApp's box |
| 7 | Alt+Shift+T | panel opens/closes |
| 8 | Type text in WhatsApp's box, click "Use WhatsApp draft" | text copied into the panel |
| 9 | Stop the backend, Translate | "Can't reach the TeluguConnect server." + Retry; your text is kept |
| 10 | Insert Roman, then switch tone and Translate again | Roman in the box; formal uses మీరు |
| 11 | Dark mode in WhatsApp/OS | panel readable |

If step 2 or 4 fails after a WhatsApp update, update `COMPOSE_SELECTORS` in
`src/content/whatsapp.ts`. That's the only place WhatsApp's markup appears.

## 7. Common errors

| Symptom | Cause | Fix |
|---|---|---|
| Popup: "TeluguConnect has no permission to reach the server" | custom URL saved without granting access | Settings → Test & save again and click Allow |
| Popup: "Can't reach the TeluguConnect server." | backend not running / wrong URL | start the backend; check `curl http://127.0.0.1:8000/health` |
| "Translator is starting or unavailable" | models still loading (~20–40 s after start) | wait, then Retry |
| "TeluguConnect was updated. Reload this page." | extension reloaded while WhatsApp tab open | reload the WhatsApp tab |
| No తె button | setting off, or tab opened before install | Settings → Show the తె button; reload WhatsApp |
| Insert says "Copied… press Ctrl+V" | WhatsApp changed its editor | paste manually; update the adapter (section 6) |
| Alt+Shift+T does nothing | shortcut taken by another extension | `chrome://extensions/shortcuts` |
| `npm run build`: TS errors | type errors in `src/` | fix them; the build type-checks first |
| e2e: `spawn UNKNOWN` / side-by-side error | Chromium in a virtualized `%LOCALAPPDATA%` | `npm run e2e:install` (project-local browser) |
| e2e: popup test times out at "Server ready" | backend not on 127.0.0.1:8000 | start it first |

## 8. Not done yet (later phases)
- Publishing to the Chrome Web Store (needs the hosted https backend, Phase 8, plus store listing and privacy policy).
- Backend authentication / rate limiting (Phase 8). The 429 handling is already in the client.
- Romanised-Telugu input and other known model limits: see [evaluation.md](evaluation.md).

## Phase 8: access key and release package

- **Access key:** Settings has an *Access key (if required)* field. It is sent as `Authorization: Bearer …`,
  checked with the server on Test & save, and kept in `chrome.storage.local` (this computer only, never
  synced). If the key is missing or wrong, the extension shows "Access key missing or wrong. Check Settings."
- **Release:** `npm run package -- --backend https://your-server` runs the tests and builds with your
  server as the default. It narrows host permissions to that server and writes
  `release\teluguconnect-chrome-<version>.zip` for the Chrome Web Store. See [deployment.md](deployment.md).
