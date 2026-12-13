"""FastAPI entry point.

Run (from the backend/ folder, venv active):
    uvicorn app.main:app --reload --no-access-log
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.errors import register_error_handlers
from app.api.routes import health, settings as settings_routes, translate
from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.middleware import AccessLogMiddleware, BodySizeLimitMiddleware
from app.security import SecurityMiddleware, parse_key_hashes
from app.services.translation_service import build_pipeline

logger = logging.getLogger("teluguconnect")


def check_production(settings: Settings, key_hashes: list[str]) -> None:
    """Refuse unsafe production settings; warn about risky ones."""
    if not settings.is_production:
        return
    problems = []
    if "*" in settings.cors_origin_list or settings.cors_origin_regex.strip() in (".*", "^.*$", ".+"):
        problems.append("CORS allows every origin")
    if settings.translation_engine == "mock" or settings.transliteration_engine == "mock":
        problems.append("mock engines selected")
    if settings.log_level.upper() == "DEBUG":
        problems.append("LOG_LEVEL=DEBUG")
    if problems:
        raise RuntimeError("Unsafe production settings: " + "; ".join(problems))
    if not key_hashes:
        logger.warning("production without ACCESS_KEY_HASHES: anyone who knows the URL can use the server "
                       "(rate limit: %s/min per IP)", settings.rate_limit_per_minute)
    if settings.rate_limit_per_minute == 0:
        logger.warning("production with rate limiting off")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    key_hashes = parse_key_hashes(settings.access_key_hashes)
    check_production(settings, key_hashes)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Models are loaded once here (Phase 2 loads IndicTrans2/IndicXlit).
        app.state.pipeline = build_pipeline(settings)
        logger.info(
            "startup env=%s translation_engine=%s transliteration_engine=%s",
            settings.app_env,
            settings.translation_engine,
            settings.transliteration_engine,
        )
        yield
        logger.info("shutdown")

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "English → Telugu translation and Roman Telugu transliteration for "
            "TeluguConnect clients. Message text is never logged or stored."
        ),
        lifespan=lifespan,
        # Hide interactive docs in production.
        docs_url=None if settings.is_production else "/docs",
        openapi_url=None if settings.is_production else "/openapi.json",
        redoc_url=None if settings.is_production else "/redoc",
    )

    # Middleware order: last added runs first, so a request passes
    # AccessLog -> CORS -> BodySizeLimit -> Security -> routes.
    # CORS sits outside the guards so browsers can read 401/413/429/503 errors too.
    app.add_middleware(
        SecurityMiddleware,
        key_hashes=key_hashes,
        rate_limit_per_minute=settings.rate_limit_per_minute,
        max_pending=settings.max_pending_translations,
        production=settings.is_production,
    )
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
        allow_credentials=False,
    )
    app.add_middleware(AccessLogMiddleware)

    app.state.settings = settings
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(translate.router)
    app.include_router(settings_routes.router)
    return app


app = create_app()
