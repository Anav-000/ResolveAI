"""Health check endpoints for liveness and readiness probes."""

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine

from app.core.config import Settings, get_settings
from app.core.database import check_db_connection, engine
from app.schemas.common import ApiResponse, error_response, success_response
from app.schemas.health import DatabaseCheckStatus, LivenessData, ReadinessData

router = APIRouter(prefix="/health", tags=["Health"])


def get_db_engine() -> Engine:
    """Dependency returning the active SQLAlchemy engine (overridable in tests)."""
    return engine


@router.get(
    "/live",
    response_model=ApiResponse[LivenessData],
    summary="Service liveness probe",
)
async def get_liveness(
    settings: Settings = Depends(get_settings),
) -> ApiResponse[LivenessData]:
    """Return process liveness without querying external dependencies."""
    payload = LivenessData(
        status="alive",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )
    return success_response(payload)


@router.get(
    "/ready",
    response_model=ApiResponse[ReadinessData],
    summary="Service readiness probe with real database check",
)
async def get_readiness(
    settings: Settings = Depends(get_settings),
    db_engine: Engine = Depends(get_db_engine),
) -> ApiResponse[ReadinessData] | JSONResponse:
    """Verify live database connectivity before reporting the API as ready."""
    connected, latency_ms, db_error = check_db_connection(db_engine)
    db_status = DatabaseCheckStatus(
        connected=connected,
        dialect=db_engine.dialect.name,
        latency_ms=latency_ms,
        error=db_error,
    )

    if not connected:
        error_payload = error_response(
            code="DATABASE_UNAVAILABLE",
            message="Database connectivity check failed",
            details=ReadinessData(
                status="not_ready",
                service=settings.app_name,
                version=settings.app_version,
                environment=settings.environment,
                database=db_status,
            ).model_dump(mode="json"),
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=error_payload.model_dump(mode="json"),
        )

    readiness_payload = ReadinessData(
        status="ready",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database=db_status,
    )
    return success_response(readiness_payload)
