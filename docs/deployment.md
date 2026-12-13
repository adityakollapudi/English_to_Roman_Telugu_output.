# Phase 8 – Deployment

How to run the TeluguConnect backend on a server that phones, PCs and browsers can reach over
HTTPS, and how to build the three apps for release.

## 1. What the backend needs (measured, not assumed)

These numbers were measured on the development laptop (i5-1335U, CPU only) with the production
settings (IndicTrans2 200M distilled, 5 beams, plus IndicXlit):

| Item | Measured |
|---|---|
| Model files | IndicTrans2 **1.1 GB** (`model.safetensors`) + IndicXlit 45 MB |
| RAM after start | 1.2 GB in use, 1.9 GB committed |
| RAM peak under load | **1.4 GB** in use, 2.5 GB committed |
| Start-up (model load) | about 17 s |
| One translation | median 1.1–1.3 s, longest seen 4.5 s (5-sentence message) |
| Throughput | about 1.4 translations/s (the model runs one request at a time) |
| GPU | not needed |

What that means for the server:

| Server | Verdict |
|---|---|
| 1 GB RAM VPS / free tiers (512 MB–1 GB) | **Too small**: the model alone does not fit |
| Vercel, Netlify and other serverless function hosts | **Won't work**: functions are limited to a few hundred MB, and PyTorch plus the model is about 2 GB |
| **Oracle Cloud Always Free** (Ampere A1 ARM, up to 4 OCPU / 24 GB) | **Best free option**: always on, plenty of memory. The image builds and runs on ARM (`linux/arm64`, see §6) |
| Hugging Face Spaces (free CPU) | Works, but sleeps when unused; the first request after that waits for the model and times out in the apps |
| Serverless / scale-to-zero | Poor fit: every cold start loads 1.1 GB (about 20 s), longer than the apps' 15 s timeout |
| **2 vCPU, 4 GB RAM VPS** | **Minimum.** Fine for a family or small group. Expect about 1 translation/s (slower vCPUs than this laptop) |
| 4 vCPU, 8 GB RAM | Comfortable; room for the OS, Caddy and updates |
| GPU instance | Not worth the cost at this traffic |

Use 1 worker process. Each worker loads its own 1.1 GB copy of the model, and requests are serialised
anyway. Bursts are handled by the busy guard: at most `MAX_PENDING_TRANSLATIONS` requests wait, and the
rest get an immediate "busy" answer (see [security.md](security.md)).

### Oracle Cloud Always Free (ARM)

1. Sign up at cloud.oracle.com. A card is needed for verification; Always Free resources are not charged.
   Pick your home region carefully, because it can't be changed later.
2. **Compute → Instances → Create instance:**
   - image **Ubuntu 24.04**
   - shape **Ampere → VM.Standard.A1.Flex** with 2–4 OCPUs and 12–24 GB memory
   - upload your SSH public key

   If it says "out of capacity", try another availability domain or try again later.
3. **Networking → the instance's subnet → Security list:** add ingress rules for TCP 80 and 443 from
   `0.0.0.0/0`. Ubuntu on Oracle also has its own firewall rules; open the ports there too:

```bash
sudo iptables -I INPUT 6 -p tcp -m multiport --dports 80,443 -j ACCEPT && sudo netfilter-persistent save
```

4. Continue with Option A below. Docker builds the ARM image on the server automatically.
   Oracle may reclaim Always Free VMs that stay almost completely idle for a long time; a server
   that is actually used for translations is normally fine.

Disk: about 3 GB (Python + CPU PyTorch about 1 GB, models 1.2 GB, image layers).

## 2. Option A: Docker + Caddy (recommended)

Files: [backend/Dockerfile](../backend/Dockerfile), [deploy/docker-compose.yml](../deploy/docker-compose.yml),
[deploy/Caddyfile](../deploy/Caddyfile).

> **Tested locally** in Docker Desktop (WSL 2) with `DOMAIN=localhost`. Caddy then uses its own local
> certificate instead of Let's Encrypt; see "Trying the stack on your PC" below and the results in §6.
> The one thing not tested here is the real Let's Encrypt certificate, which needs a public domain.

On an Ubuntu 24.04 server with a domain name (for example `api.example.com`):

1. **Point DNS** for `api.example.com` (A/AAAA record) at the server. Open ports 80 and 443 only.

2. **Install Docker:**

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER   # log out and in again
```

3. **Copy the project and the models** to the server. The models are never put into the image:

```bash
git clone <your repo> teluguconnect && cd teluguconnect/deploy
mkdir -p models
# from your PC (PowerShell), copy the two model folders:
#   scp -r C:\path\to\indictrans2-en-indic-dist-200M user@server:~/teluguconnect/deploy/models/
#   scp -r ..\backend\model_cache\indicxlit-indic-en   user@server:~/teluguconnect/deploy/models/
```

4. **Create access keys** (recommended: one per person or device). On any machine with the backend
   venv, run this once per key:

```powershell
cd backend; .\.venv\Scripts\python scripts\make_access_key.py
```

   It prints the key (give it to that person) and its hash. Only the hash goes on the server.

5. **Production settings:**

```bash
cp ../backend/.env.production.example ../backend/.env.production
nano ../backend/.env.production     # CORS_ORIGINS, ACCESS_KEY_HASHES=<hash1>,<hash2>, RATE_LIMIT_PER_MINUTE
chmod 600 ../backend/.env.production
```

6. **Start:**

```bash
DOMAIN=api.example.com docker compose up -d --build
docker compose ps          # backend "healthy" after about 1–2 min (model load)
curl https://api.example.com/health
```

   Expected: `{"status":"ok", … "environment":"production", … "auth_required":true}`. Caddy fetches
   the Let's Encrypt certificate automatically on the first request.

What the stack does for security:
- Only Caddy is published. The backend has no public port, runs as a non-root user in a read-only
  container with all capabilities dropped, and is capped at 3 GB of memory.
- Caddy limits bodies to 32 KB, serves only `/health` and `/api/v1/*`, adds HSTS and keeps no access log
  (it would contain IPs).
- The backend refuses to start with unsafe production settings: CORS `*`, mock engines, or DEBUG logging.

### Trying the stack on your PC (Docker Desktop)

```powershell
cd deploy
mkdir models   # copy indictrans2-en-indic-dist-200M\ and indicxlit-indic-en\ in here (git-ignored)
copy ..\backend\.env.production.example ..\backend\.env.production   # set CORS_ORIGINS=https://localhost and a key hash
$env:DOMAIN="localhost"; docker compose -p teluguconnect up -d --build
docker cp teluguconnect-caddy-1:/data/caddy/pki/authorities/local/root.crt caddy-root.crt
curl.exe --ssl-no-revoke --cacert caddy-root.crt https://localhost/health
```

- The image build takes a few minutes the first time and produces a 1.9 GB image (Python with CPU PyTorch).
- `--ssl-no-revoke` is needed only because Windows curl can't check revocation for a local CA.
- To run the apps' tests against it, trust `caddy-root.crt` for the test run only:
  - Python: `SSL_CERT_FILE`
  - Node: `NODE_EXTRA_CA_CERTS`
  - Java: a truststore via `JAVA_TOOL_OPTIONS`

  Don't add it to the Windows certificate store.
- Stop the stack with `docker compose -p teluguconnect down`.

Updating: `git pull && docker compose up -d --build`. Back up only `backend/.env.production`; the
server keeps no other data.

## 3. Option B: Linux VM without Docker (systemd + Caddy)

Files: [deploy/systemd/teluguconnect.service](../deploy/systemd/teluguconnect.service), [deploy/systemd/Caddyfile](../deploy/systemd/Caddyfile).

```bash
sudo apt install -y python3.11 python3.11-venv build-essential caddy
sudo useradd --system --home /opt/teluguconnect teluguconnect
sudo mkdir -p /opt/teluguconnect && sudo chown $USER /opt/teluguconnect
# copy backend/ to /opt/teluguconnect/backend and the two model folders to /opt/teluguconnect/models
cd /opt/teluguconnect/backend
python3.11 -m venv .venv
.venv/bin/pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.txt -r requirements-ml.txt
cp .env.production.example .env && nano .env     # set the model paths (commented in the file) and keys
sudo chown -R teluguconnect /opt/teluguconnect && sudo chmod 600 .env
sudo cp ../../deploy/systemd/teluguconnect.service /etc/systemd/system/   # adjust paths if different
sudo systemctl daemon-reload && sudo systemctl enable --now teluguconnect
sudo cp ../../deploy/systemd/Caddyfile /etc/caddy/Caddyfile && sudo nano /etc/caddy/Caddyfile   # your domain
sudo systemctl reload caddy
journalctl -u teluguconnect -f     # "startup env=production …"
```

## 4. Point the apps at the server

Users do this once in each app's settings: server `https://api.example.com`, plus their access key if
the server has keys. **Test & save** verifies both before saving.

- **Chrome:** extension Settings → Translation server + Access key → Test & save
- **Windows:** tray → Settings → server + access key → Test → Save
- **Android:** TeluguConnect app → Server + Access key → Test & save

Or build releases that already default to your server (§5); users then only enter their key.

## 5. Release builds of the apps

| App | Command | Output | Signing |
|---|---|---|---|
| Chrome | `cd chrome-extension; npm run package -- --backend https://api.example.com` | `release\teluguconnect-chrome-<ver>.zip` | the Chrome Web Store signs it |
| Windows | `cd windows-app; .\scripts\release.ps1 -BackendUrl https://api.example.com [-CertThumbprint …]` | `release\TeluguConnect-windows-<ver>.zip` | optional Authenticode certificate (without it SmartScreen warns) |
| Android | `cd android; .\gradlew.bat assembleRelease -PbackendUrl=https://api.example.com` | `app\build\outputs\apk\release\app-release.apk` | `android\keystore.properties` (below) |

Each release build bakes the server URL in as the default, and requires https. What each one also does:
- **Chrome:** runs the unit tests, builds, and narrows the manifest. It gets host permission for your
  server only, and other servers must be https.
- **Windows:** runs the tests, builds with PyInstaller, then zips. The temporary `_release.py` is always
  removed again.
- **Android:** refuses to build without an https `-PbackendUrl`. It is minified and contains no
  cleartext-traffic exception.

**Android signing key:** create it once and keep it safe. If you lose it, you can't update the app.

```powershell
& "C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe" -genkeypair -keystore C:\keys\teluguconnect-release.jks -storetype PKCS12 -alias teluguconnect -keyalg RSA -keysize 4096 -validity 10000
```

Then create `android\keystore.properties`. It is git-ignored; never commit it:

```
storeFile=C:/keys/teluguconnect-release.jks
storePassword=…
keyAlias=teluguconnect
keyPassword=…
```

For Google Play, use `.\gradlew.bat bundleRelease -PbackendUrl=…` (an AAB). That uses the same
settings but was not run here. The Play listing also needs the Data safety form: only the text the user
submits is sent, nothing is stored or shared, and the access key is stored encrypted on the device.

## 6. What was verified on the development PC

| Check | Result |
|---|---|
| Backend in production mode with the deployment's uvicorn options | HSTS present, `Server` header removed, `/docs` and `/openapi.json` 404, `environment: production` |
| Access key required | no key → 401, wrong key → 401, valid key → translation |
| Rate limit (set to 5/min) | the 6th request → 429 with `Retry-After: 53` |
| Unknown browser origin | no CORS header |
| Server log | paths, statuses and timings only. No text, keys or IPs |
| All 3 apps against the key-protected production-mode server | **37 / 37** integration cases passed |
| Android on the emulator against that server | key typed into setup, "Access key accepted"; settings file holds only the Keystore ciphertext; keyboard and selection menu translate (19/19 checks) |
| Chrome release package | manifest host permission = server only; default URL baked in |
| Windows release | tests → exe → zip; `_release` module with the URL inside the exe; source tree clean |
| Android release | build refused without `-PbackendUrl`; signed APK (test key) 138 KB with the URL baked in |
| Docker image | builds (1.9 GB); model loads in 14 s from the read-only `/models` mount; container `healthy` |
| Container hardening | runs as `app` (uid 10001); `/srv` and `/models` read-only; capabilities `ALL` dropped; `no-new-privileges`; 3 GB cap |
| Container memory | about 645 MB under load (`docker stats`; the model file is memory-mapped, so its pages count as cache), Caddy 18 MB |
| Caddy front (`DOMAIN=localhost`) | HTTPS with HSTS; http → https (308); `/docs`, `/openapi.json`, `/` → 404; 40 KB body stopped by Caddy (413) |
| Backend port | not reachable from the host; only 80/443 are published |
| All 3 apps over HTTPS through Caddy, with an access key | **37 / 37** cases; median 0.5 s per translation (Linux PyTorch is faster than on Windows) |
| Busy guard through Caddy (20 at once) | 6 × 200 (slowest 7.9 s), 14 × 503 `busy` within 0.14 s |
| Mixed load test through Caddy | 66 requests, 0 unexpected, 1.38 requests/s |
| Fake `X-Forwarded-For` (keys off, 3/min) | ignored: the 4th request is still 429, so the per-IP limit can't be dodged |
| Container log | no message text, keys or IPs |
| ARM image (`linux/arm64`, for Oracle Ampere), built under emulation | builds in 10 min; same hardening; model loads; **15 / 15 translations identical** to the x86 image. Speed under emulation (30–100 s per request) says nothing about a real ARM server |
| Let's Encrypt certificate | **not tested**: needs a public domain pointing at a server |

## 7. Common problems

| Symptom | Cause | Fix |
|---|---|---|
| `RuntimeError: Unsafe production settings` at start | CORS `*`, mock engines or DEBUG in production | fix `.env.production`; the message names the problem |
| `/health` says `degraded` | model folder not found or incomplete | check the `/models` mount (or the model paths for systemd); look for `load_failed` in the logs |
| Container killed, restart loop | under 3–4 GB RAM | use a bigger server; keep 1 worker |
| Apps say "Access key missing or wrong" | key not entered, mistyped or revoked | paste it again in Settings → Test & save |
| Apps say "starting or unavailable" often | server busy (503) or still loading | more CPU, or raise `MAX_PENDING_TRANSLATIONS` (keep it at or below 10 s / median time) |
| Java/Android client: `SSLException: internal_error` on a local test | the client sent no TLS server name (Java omits it for `localhost`) | already handled by `default_sni` in the Caddyfiles; real domains always send it |
| Caddy has no certificate | DNS not pointing at the server, or port 80/443 closed | fix DNS / firewall; `docker compose logs caddy` |
| Everyone is rate-limited at once | apps behind one NAT share an IP when keys are off | turn on access keys (limits then apply per key) or raise the limit |
