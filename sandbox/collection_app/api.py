"""Isolated FastAPI application for the fictional collection management sandbox."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from sandbox.collection_app.config import SandboxConfig, get_sandbox_config
from sandbox.collection_app.database import create_sandbox_engine, init_and_seed_sandbox
from sandbox.collection_app.logger import read_sandbox_logs
from sandbox.collection_app.services.calling import check_calling_eligibility
from sandbox.collection_app.services.dashboard import get_dashboard_summary
from sandbox.collection_app.services.payments import list_payment_records
from sandbox.collection_app.services.reports import generate_collection_report


class CallingEligibilityRequest(BaseModel):
    agent_role: str = Field(default="agent")
    customer_timezone: str | None = Field(default="Asia/Kolkata")
    local_time_iso: str | None = Field(default=None)


def create_sandbox_app(workspace_root: Path | None = None) -> FastAPI:
    """Build a self-contained FastAPI app bound to a specific sandbox or workspace."""
    cfg: SandboxConfig = get_sandbox_config(workspace_root)
    init_and_seed_sandbox(workspace_root, reset=False)
    engine = create_sandbox_engine(cfg.db_path)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)

    def get_sandbox_db() -> Generator[Session, None, None]:
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = FastAPI(title="Collection Management Sandbox", version="0.1.0")

    @app.get("/health")
    def sandbox_health() -> dict[str, Any]:
        return {
            "status": "healthy",
            "sandbox_db": str(cfg.db_path),
            "timezone": cfg.timezone_name,
            "calling_window": f"{cfg.calling_start_hour:02d}:00-{cfg.calling_end_hour:02d}:00",
            "fault_injection_enabled": cfg.fault_injection_enabled,
        }

    @app.get("/dashboard/summary")
    def dashboard_summary(
        date: str | None = Query(default=None),
        db: Session = Depends(get_sandbox_db),
    ) -> dict[str, Any]:
        return get_dashboard_summary(db, target_date=date, log_path=cfg.log_path)

    @app.get("/payments")
    def payments(
        date: str | None = Query(default=None),
        payment_status: str | None = Query(default=None, alias="status"),
        method: str | None = Query(default=None),
        db: Session = Depends(get_sandbox_db),
    ) -> dict[str, Any]:
        items = list_payment_records(
            db,
            transaction_date=date,
            status=payment_status,
            payment_method=method,
            log_path=cfg.log_path,
        )
        return {"count": len(items), "items": items}

    @app.post("/calling/eligibility")
    def calling_eligibility(payload: CallingEligibilityRequest) -> dict[str, Any]:
        try:
            return check_calling_eligibility(
                config=cfg,
                agent_role=payload.agent_role,
                customer_timezone=payload.customer_timezone,
                local_time_iso=payload.local_time_iso,
                log_path=cfg.log_path,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

    @app.get("/reports/collection")
    def collection_report(
        role: str = Query(default="supervisor"),
        date: str | None = Query(default=None),
        include_pii: bool = Query(default=False),
        db: Session = Depends(get_sandbox_db),
    ) -> dict[str, Any]:
        try:
            return generate_collection_report(
                db,
                requester_role=role,
                target_date=date,
                include_pii=include_pii,
                log_path=cfg.log_path,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    @app.get("/logs")
    def logs(
        level: str | None = Query(default=None),
        component: str | None = Query(default=None),
        contains: str | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        entries = read_sandbox_logs(
            cfg.log_path,
            level=level,
            component=component,
            contains=contains,
            limit=limit,
        )
        return {"count": len(entries), "entries": entries}

    @app.post("/reset")
    def reset_sandbox() -> dict[str, Any]:
        result = init_and_seed_sandbox(workspace_root, reset=True)
        return {"status": "reset_complete", **result}

    return app
