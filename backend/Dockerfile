# TeluguConnect backend: CPU image (no GPU needed; see docs/deployment.md for sizing).
#
#   docker build -t teluguconnect-backend backend
#
# Models are NOT baked into the image (1.1 GB, and the download needs a Hugging Face token,
# which must never end up in an image layer). They are mounted read-only at /models.
# The container runs read-only; the model's remote code and caches go to the /tmp tmpfs.

# ---- build stage: compile wheels (IndicTransToolkit has C extensions) -----------------
FROM python:3.11-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
RUN python -m venv /venv
ENV PATH=/venv/bin:$PATH
COPY requirements.txt requirements-ml.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt -r requirements-ml.txt

# ---- runtime stage ----------------------------------------------------------------------
FROM python:3.11-slim
ENV PATH=/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    TRANSLATION_ENGINE=indictrans2 \
    TRANSLITERATION_ENGINE=indicxlit \
    INDICTRANS2_MODEL=/models/indictrans2-en-indic-dist-200M \
    INDICXLIT_DIR=/models/indicxlit-indic-en \
    MODEL_CACHE_DIR=/tmp/model_cache \
    HF_HUB_OFFLINE=1 \
    HOME=/tmp \
    HF_HOME=/tmp/hf \
    XDG_CACHE_HOME=/tmp/cache
COPY --from=build /venv /venv
RUN useradd --system --uid 10001 --no-create-home app
WORKDIR /srv
COPY --chown=app:app app ./app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if b'\"ok\"' in urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).read() else 1)"
# One worker: each worker would load its own 1.1 GB model copy; the busy guard handles bursts.
# --proxy-headers: the real client IP comes from Caddy (the only thing that can reach this port).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", \
     "--no-access-log", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
