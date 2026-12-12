"""Control-plane proxy endpoints exposing the baseline collection sandbox to the UI."""

from collections.abc import Generator
from pathlib import Path
import sys
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.api.v1.auth import get_authenticated_actor
from app.api.v1.cases import _require_permission
from app.core.identity import ActorContext
from app.schemas.common import ApiResponse, success_response
from sandbox.collection_app.config import get_sandbox_config
from sandbox.collection_app.database import create_sandbox_engine, init_and_seed_sandbox
from sandbox.collection_app.logger import read_sandbox_logs
from sandbox.collection_app.services.calling import check_calling_eligibility
from sandbox.collection_app.services.dashboard import get_dashboard_summary
from sandbox.collection_app.services.payments import list_payment_records
from sandbox.collection_app.services.reports import generate_collection_report

router = APIRouter(prefix="/sandbox", tags=["Collection Sandbox"])


class SandboxCallingCheckRequest(BaseModel):
    agent_role: str = Field(default="agent")
    customer_timezone: str = Field(default="Asia/Kolkata")
    local_time_iso: str | None = Field(default=None)


def _get_sandbox_db() -> Generator[Session, None, None]:
    cfg = get_sandbox_config()
    if not cfg.db_path.exists():
        init_and_seed_sandbox(reset=False)
    engine = create_sandbox_engine(cfg.db_path)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


@router.get("/health", response_model=ApiResponse[dict[str, Any]])
def get_sandbox_health(
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[dict[str, Any]]:
    _require_permission(actor, "cases:read")
    cfg = get_sandbox_config()
    if not cfg.db_path.exists():
        init_and_seed_sandbox(reset=False)
    return success_response(
        {
            "status": "healthy",
            "sandbox_db": str(cfg.db_path),
            "timezone": cfg.timezone_name,
            "calling_window": f"{cfg.calling_start_hour:02d}:00-{cfg.calling_end_hour:02d}:00",
            "fault_injection_enabled": cfg.fault_injection_enabled,
            "is_sample_sandbox": True,
        }
    )


@router.get("/dashboard/summary", response_model=ApiResponse[dict[str, Any]])
def get_sandbox_dashboard(
    date: str | None = Query(default=None),
    db: Session = Depends(_get_sandbox_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[dict[str, Any]]:
    _require_permission(actor, "cases:read")
    cfg = get_sandbox_config()
    return success_response(get_dashboard_summary(db, target_date=date, log_path=cfg.log_path))


@router.get("/payments", response_model=ApiResponse[dict[str, Any]])
def get_sandbox_payments(
    date: str | None = Query(default=None),
    payment_status: str | None = Query(default=None, alias="status"),
    method: str | None = Query(default=None),
    db: Session = Depends(_get_sandbox_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[dict[str, Any]]:
    _require_permission(actor, "cases:read")
    cfg = get_sandbox_config()
    items = list_payment_records(
        db,
        transaction_date=date,
        status=payment_status,
        payment_method=method,
        log_path=cfg.log_path,
    )
    return success_response({"count": len(items), "items": items})


@router.post("/calling/eligibility", response_model=ApiResponse[dict[str, Any]])
def post_sandbox_calling_eligibility(
    payload: SandboxCallingCheckRequest,
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[dict[str, Any]]:
    _require_permission(actor, "cases:read")
    cfg = get_sandbox_config()
    try:
        res = check_calling_eligibility(
            config=cfg,
            agent_role=payload.agent_role,
            customer_timezone=payload.customer_timezone,
            local_time_iso=payload.local_time_iso,
            log_path=cfg.log_path,
        )
        return success_response(res)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/reports/collection", response_model=ApiResponse[dict[str, Any]])
def get_sandbox_report(
    role: str = Query(default="supervisor"),
    date: str | None = Query(default=None),
    include_pii: bool = Query(default=False),
    db: Session = Depends(_get_sandbox_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[dict[str, Any]]:
    _require_permission(actor, "cases:read")
    cfg = get_sandbox_config()
    try:
        data = generate_collection_report(
            db,
            requester_role=role,
            target_date=date,
            include_pii=include_pii,
            log_path=cfg.log_path,
        )
        return success_response(data)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/logs", response_model=ApiResponse[dict[str, Any]])
def get_sandbox_logs_endpoint(
    level: str | None = Query(default=None),
    component: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[dict[str, Any]]:
    _require_permission(actor, "cases:read")
    cfg = get_sandbox_config()
    entries = read_sandbox_logs(cfg.log_path, level=level, component=component, limit=limit)
    return success_response({"count": len(entries), "entries": entries})


@router.post("/reset", response_model=ApiResponse[dict[str, Any]])
def post_sandbox_reset(
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[dict[str, Any]]:
    _require_permission(actor, "sandbox:reset")
    result = init_and_seed_sandbox(reset=True)
    return success_response({"status": "reset_complete", **result})
