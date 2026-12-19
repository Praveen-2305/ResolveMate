from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.core.database import check_database_connection, get_engine
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_settings),
) -> HealthResponse | JSONResponse:
    """Return service liveness and PostgreSQL connectivity status."""
    timestamp = datetime.now(timezone.utc)

    if not settings.database_url:
        return HealthResponse(
            status="ok",
            database="not_configured",
            app_name=settings.app_name,
            version=settings.app_version,
            environment=settings.environment,
            timestamp=timestamp,
        )

    engine = get_engine(settings)
    is_connected = check_database_connection(engine)

    if not is_connected:
        payload = HealthResponse(
            status="degraded",
            database="disconnected",
            app_name=settings.app_name,
            version=settings.app_version,
            environment=settings.environment,
            timestamp=timestamp,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )

    return HealthResponse(
        status="ok",
        database="connected",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp=timestamp,
    )
