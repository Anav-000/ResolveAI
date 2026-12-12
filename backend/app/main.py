"""ResolveAI FastAPI application entrypoint."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.database import SessionLocal, check_db_connection, engine
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.services.governance_service import evaluate_due_follow_ups
from app.services.knowledge_seed import ensure_seed_data


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Handle application startup and graceful shutdown."""
    settings: Settings = app.state.settings
    logger = get_logger(__name__)
    connected, latency_ms, db_error = check_db_connection(engine)

    # Seed sample sandbox knowledge & roles idempotently only if migrations were applied
    if connected and settings.environment != "test":
        try:
            inspector = inspect(engine)
            if inspector.has_table("knowledge_records") and inspector.has_table("cases"):
                with SessionLocal() as db:
                    ensure_seed_data(db)
        except Exception as exc:
            logger.warning("Startup seed skipped or failed: %s", exc)
    logger.info(
        "ResolveAI backend starting",
        extra={
            "extra_fields": {
                "service": settings.app_name,
                "version": settings.app_version,
                "environment": settings.environment,
                "db_connected": connected,
                "db_latency_ms": latency_ms,
                "db_error": db_error,
            }
        },
    )
    worker_task: asyncio.Task[None] | None = None
    if connected and settings.environment != "test" and settings.enable_background_followup_worker:
        async def _followup_loop() -> None:
            interval = max(10, settings.followup_worker_interval_seconds)
            while True:
                try:
                    await asyncio.sleep(interval)
                    with SessionLocal() as worker_db:
                        res = evaluate_due_follow_ups(worker_db)
                        if res.notifications_created > 0:
                            worker_db.commit()
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    logger.warning("Follow-up scheduler iteration failed: %s", exc)

        worker_task = asyncio.create_task(_followup_loop())

    try:
        yield
    finally:
        if worker_task is not None:
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task
        engine.dispose()
        logger.info("ResolveAI backend shutdown complete")


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Create and configure the ResolveAI FastAPI application."""
    settings = custom_settings or get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="ResolveAI Autonomous Product & Engineering Agent Platform",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    application.state.settings = settings
    if custom_settings is not None:
        application.dependency_overrides[get_settings] = lambda: settings

    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.backend_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    register_exception_handlers(application)
    application.include_router(api_v1_router)

    return application


app = create_app()
