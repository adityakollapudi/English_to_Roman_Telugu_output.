# Setup (Windows)

## Prerequisites

| Tool | Version | Needed for | Check |
|---|---|---|---|
| Python | **3.11** (64-bit) | backend, Windows app | `py -3.11 --version` |
| Git | any recent | version control | `git --version` |
| VS Code | latest | editing | – |
| Node.js | 20 LTS+ | Chrome extension (Phase 4) | `node --version` |
| Android Studio | latest stable (JDK 17 bundled) | Android (Phase 6) | – |
| Chrome | latest | extension testing | – |

Why Python 3.11 and not 3.12+/3.14: the IndicTrans2/IndicXlit tool-chain (PyTorch,
sentencepiece, IndicTransToolkit) is most reliable on 3.11. Install from
https://www.python.org/downloads/ if `py -3.11` fails (tick "Add python.exe to PATH").

## Backend – first run

PowerShell, from the `TeluguConnect\backend` folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
copy .env.example .env
pytest
uvicorn app.main:app --reload --no-access-log
```

If `Activate.ps1` is blocked: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
(one-time), or just call `.\.venv\Scripts\python.exe -m uvicorn ...` directly.

`--no-access-log` is intentional: our own middleware logs requests without query
strings or bodies.

Open:
- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- Health: http://127.0.0.1:8000/health

## Backend – Phase 2: real models (CPU)

Needs ~3 GB disk and ~3 GB free RAM. From `backend\`, venv active:

```powershell
pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-ml.txt
```

`IndicTransToolkit` has no Windows wheel and is compiled during install. That needs
"Desktop development with C++" from Visual Studio Build Tools 2022
(https://visualstudio.microsoft.com/visual-cpp-build-tools/). If you see
`Microsoft Visual C++ 14.0 or greater is required`, install that and retry.

Hugging Face access (IndicTrans2 is gated, approval is instant):
1. Sign in and click **Agree and access** on https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M
2. Create a **Read** token: https://huggingface.co/settings/tokens
3. Either set `HF_TOKEN=hf_...` in `backend\.env` **and save**, or run `huggingface-cli login`.

Alternative (what this machine uses): download IndicTrans2 yourself into a folder,
e.g. `huggingface-cli download ai4bharat/indictrans2-en-indic-dist-200M --revision 2cfd0a20057756d756bf3e53528f492afc52f91a --local-dir C:\path\indictrans2-en-indic-dist-200M`,
then set `INDICTRANS2_MODEL=C:/path/indictrans2-en-indic-dist-200M` in `.env`. A local
folder needs no token and works offline (`HF_HUB_OFFLINE=1`).

Download and prepare both models:

```powershell
python scripts\download_models.py
```

Make sure `.env` has `TRANSLATION_ENGINE=indictrans2` and `TRANSLITERATION_ENGINE=indicxlit`,
then start the server. Startup takes 10–30 s while models load. `GET /health` shows
`"status": "ok"` when both are ready, or `"degraded"` with the reason (dev only).

Tests:

```powershell
pytest                                    # fast, mock engines
$env:RUN_MODEL_TESTS="1"; pytest tests\test_models_integration.py -v -s   # real models
```

## Environment variables

All live in `backend/.env` (template: `.env.example`). See comments in that file.
`.env` is git-ignored; never put secrets in client apps.

## Common errors

| Error | Cause | Fix |
|---|---|---|
| `No suitable Python runtime found` | 3.11 not installed | install Python 3.11 |
| `ModuleNotFoundError: app` | started uvicorn outside `backend/` | `cd backend` or pass `--app-dir backend` |
| `[WinError 10048] address already in use` | port 8000 busy | `--port 8001`, or find it: `netstat -ano \| findstr :8000` |
| `501 mock_no_match` | Phase 1 mock only knows fixed phrases | use a phrase from `GET /api/v1/settings` → `mock_examples` |
| `/health` → `OSError: You are trying to access a gated repo` | no/invalid HF token, or licence not accepted | steps 1–3 above, save `.env`, restart |
| `503 engine_unavailable` | a model failed to load | read `engines.*.error` in `/health` |
| `model.safetensors missing` (IndicXlit) | models not prepared | `python scripts\download_models.py` |
| Very slow first request | model warm-up / CPU busy | normal; later requests are faster |
| Telugu shows as boxes | console font | Swagger in a browser renders fine; in terminal use Windows Terminal |
