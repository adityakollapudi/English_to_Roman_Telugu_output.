from fastapi import APIRouter, Depends

from app import __version__
from app.api.deps import get_app_settings, get_pipeline
from app.api.schemas.system import EngineStatus, HealthResponse
from app.config import Settings
from app.services.translation_service import TranslationPipeline

router = APIRouter(tags=["system"])


def _status(engine, show_errors: bool) -> EngineStatus:
    error = getattr(engine, "load_error", None) if show_errors else None
    return EngineStatus(name=engine.name, ready=engine.is_ready(), error=error)


@router.get(
    "/health",
    response_model=HealthResponse,
    response_model_exclude_none=True,
    summary="Liveness and engine readiness",
)
def health(
    pipeline: TranslationPipeline = Depends(get_pipeline), settings: Settings = Depends(get_app_settings)
) -> HealthResponse:
    show_errors = not settings.is_production
    engines = {
        "translation": _status(pipeline.translator, show_errors),
        "transliteration": _status(pipeline.transliterator, show_errors),
    }
    all_ready = all(e.ready for e in engines.values())
    return HealthResponse(
        status="ok" if all_ready else "degraded",
        version=__version__,
        environment=settings.app_env,
        engines=engines,
        auth_required=bool(settings.access_key_hashes.strip()),
    )
