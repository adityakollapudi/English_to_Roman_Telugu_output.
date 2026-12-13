# TeluguConnect

**Type in English, send in Telugu.** TeluguConnect translates English messages into **Telugu script**
and **Roman Telugu** (Telugu written in English letters), so you can reply on WhatsApp in Telugu without
a Telugu keyboard.

| You type | Telugu | Roman Telugu |
|---|---|---|
| Did you eat? | తిన్నావా? | Tinnava? |
| Where are you going? *(casual)* | ఎక్కడికి వెళుతున్నావు? | Ekkadiki velutunnavu? |
| Where are you going? *(formal)* | ఎక్కడికి వెళుతున్నారు? | Ekkadiki velutunnaaru? |
| Meet me at 5 pm on March 12 | మార్చి 12న సాయంత్రం 5 గంటలకు నన్ను కలవు | Marchi 12naa saayantram 5 gantalaku nannu kalavu |

It works in three places, all using one shared translation server:

| App | Where you use it | How |
|---|---|---|
| **Chrome extension** | WhatsApp Web | a TeluguConnect button next to the message box, plus a toolbar popup |
| **Windows app** | any Windows program | tray app with a global hotkey; copy or insert the result |
| **Android keyboard** | WhatsApp and any other app | a keyboard with a **తె** key, plus "TeluguConnect" in the text-selection menu |

You always press **Send** yourself. TeluguConnect never sends messages and never reads your chats.

## Screenshots

| WhatsApp Web (Chrome) | Extension popup | Android keyboard |
|---|---|---|
| <img src="chrome-extension/tests/e2e/shots/whatsapp-panel-light.png" width="300" alt="TeluguConnect panel on WhatsApp Web"> | <img src="chrome-extension/tests/e2e/shots/popup-light.png" width="260" alt="Extension popup"> | <img src="docs/images/android-keyboard-results.png" width="200" alt="Android keyboard with Telugu results"> |

## How it works

```
 Chrome extension ─┐
 Windows app ──────┼──► FastAPI backend ──► IndicTrans2 (English → Telugu)
 Android keyboard ─┘    /api/v1/translate       └──► IndicXlit (Telugu → Roman Telugu)
```

- **Translation:** [IndicTrans2](https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M)
  (AI4Bharat, distilled 200M model) runs on the CPU; no GPU needed.
- **Roman Telugu:** IndicXlit (AI4Bharat) transliterates the Telugu output into Latin letters.
- **Tone:** casual (నువ్వు) or formal (మీరు).
- **Kept as typed:** numbers, emoji, line breaks and words already in Telugu.

## Repository layout

| Folder | What's in it |
|---|---|
| [`backend/`](backend) | FastAPI server, model loading, security (access keys, rate limit), tests, Dockerfile |
| [`chrome-extension/`](chrome-extension) | Manifest V3 extension (React + TypeScript), unit and Playwright tests |
| [`windows-app/`](windows-app) | PySide6 tray app, PyInstaller build, release script |
| [`android/`](android) | Kotlin keyboard (InputMethodService) and selection menu (PROCESS_TEXT) |
| [`integration/`](integration) | one test run that sends the same 37 cases through all three apps |
| [`shared/`](shared) | API contract (OpenAPI), shared test fixtures, evaluation data set |
| [`deploy/`](deploy) | Docker Compose + Caddy (automatic HTTPS) and systemd files |
| [`docs/`](docs) | setup, API, per-app guides, security, deployment |

## Getting started (Windows)

**You need:** Python 3.11, Node.js 20+, Git. For Android, also Android Studio. The machine needs about
3 GB free disk and 4 GB of RAM. Full details are in [docs/setup.md](docs/setup.md).

### 1. Backend

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-ml.txt
copy .env.example .env
```

**Models:** IndicTrans2 is free but gated on Hugging Face. Click **Agree and access** on its
[model page](https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M), create a **Read** token, put
it in `backend\.env` as `HF_TOKEN=...`, then run:

```powershell
python scripts\download_models.py
```

**Start the server:**

```powershell
python -m uvicorn app.main:app --no-access-log
```

After about 20 s, http://127.0.0.1:8000/health shows `"status":"ok"`. You can try translations at
http://127.0.0.1:8000/docs.

> No models yet? Set `TRANSLATION_ENGINE=mock` and `TRANSLITERATION_ENGINE=mock` in `.env` to run
> everything with sample answers.

### 2. Chrome extension

```powershell
cd chrome-extension
npm install
npm run build
```

Open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked** and choose
`chrome-extension\dist`. More in [docs/chrome-extension.md](docs/chrome-extension.md).

### 3. Windows app

```powershell
cd windows-app
py -3.11 -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\python -m teluguconnect_desktop
```

More in [docs/windows-app.md](docs/windows-app.md), including building `TeluguConnect.exe`.

### 4. Android keyboard

Open `android/` in Android Studio and run it on an emulator. It connects to `http://10.0.2.2:8000`,
which is the PC as seen from the emulator. For a real phone on the same Wi-Fi, start the backend with
`--host 0.0.0.0` and enter `http://<PC's IP>:8000` in the app. More in [docs/android.md](docs/android.md).

## Testing

| What | Command | Result on the development PC |
|---|---|---|
| Backend | `cd backend; pytest` | 83 passed |
| Chrome extension | `cd chrome-extension; npm test` and `npx playwright test` | 52 unit + 9 browser tests passed |
| Windows app | `cd windows-app; .\.venv\Scripts\pytest` | 70 passed |
| Android | `cd android; .\gradlew.bat testDebugUnitTest lintDebug` | 28 passed, lint 0 errors |
| **All apps together** | `py integration\run_all.py --suites` (backend running) | **37 / 37** shared cases give identical results in all three apps |

Model quality is measured separately with an evaluation set; see [docs/evaluation.md](docs/evaluation.md).

## Deploying a server

The backend needs a machine that stays on with **at least 4 GB of RAM**: the model is 1.1 GB and the
process peaks around 1.4 GB. Serverless hosts such as Vercel can't run it.

- **Docker + Caddy** (recommended): automatic HTTPS, the backend hidden behind Caddy, locked-down
  container. Tested locally on Intel (x86) and ARM.
- **Free option:** Oracle Cloud Always Free (ARM, up to 24 GB RAM) works with the same Docker setup.
- **Release builds** of all three apps can carry your server's address built in.

Step-by-step guide: [docs/deployment.md](docs/deployment.md).

## Privacy and security

- **Only what you choose to translate is sent.** No keystroke logging, no reading of chats, no
  automatic sending.
- **No history.** Translations aren't stored, and the server logs only status codes and timings,
  never message text, keys or IP addresses.
- **Access keys (optional):** each person gets their own key, and the server stores only a hash.
  On devices the key is stored encrypted (Windows DPAPI, Android Keystore) or kept local (Chrome).
- **Abuse protection:** per-key rate limit, a busy guard for bursts, request-size limits, security
  headers, and production checks that refuse unsafe settings.
- **Minimal permissions:** the Android app only asks for Internet access, and the Chrome extension
  only for WhatsApp Web and your server.

Details: [docs/security.md](docs/security.md).

## Status

| Part | Status |
|---|---|
| Backend and models | done; translation quality measured. **Review by native Telugu speakers is still pending** |
| Chrome extension | done; checked on real WhatsApp Web |
| Windows app | done; checked on a real desktop |
| Android keyboard | done; tested on the emulator. **A check inside WhatsApp on a real phone is still pending** |
| Integration, security, deployment | done; Docker stack tested locally. Not yet deployed to a public server |

## Documentation

| Topic | Doc |
|---|---|
| Architecture | [docs/architecture.md](docs/architecture.md) |
| Setup | [docs/setup.md](docs/setup.md) |
| API reference | [docs/api.md](docs/api.md) |
| Translation quality | [docs/evaluation.md](docs/evaluation.md) |
| Chrome extension | [docs/chrome-extension.md](docs/chrome-extension.md) |
| Windows app | [docs/windows-app.md](docs/windows-app.md) |
| Android keyboard | [docs/android.md](docs/android.md) |
| Cross-app testing | [docs/integration.md](docs/integration.md) · [latest report](docs/integration-report.md) |
| Security and performance | [docs/security.md](docs/security.md) |
| Deployment and release builds | [docs/deployment.md](docs/deployment.md) |

## Credits

- [IndicTrans2](https://github.com/AI4Bharat/IndicTrans2) and
  [IndicXlit](https://github.com/AI4Bharat/IndicXlit) by AI4Bharat (MIT License). The model weights
  aren't included in this repository; they are downloaded during setup.

This project has no licence file yet. Until one is added, all rights are reserved by the author.
