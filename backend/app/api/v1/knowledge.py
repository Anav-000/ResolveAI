"""REST API endpoints for persistent organizational/sandbox knowledge."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.cases import _require_permission, get_current_actor
from app.core.database import get_db
from app.core.identity import ActorContext
from app.schemas.cases import KnowledgeRecordDTO
from app.schemas.common import ApiResponse, success_response
from app.services.case_service import list_knowledge_records

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


@router.get(
    "",
    response_model=ApiResponse[list[KnowledgeRecordDTO]],
    summary="List or search persistent knowledge records",
)
def get_knowledge(
    query: str | None = Query(default=None),
    category: str | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[KnowledgeRecordDTO]]:
    _require_permission(actor, "knowledge:read")
    records = list_knowledge_records(
        db,
        query=query,
        category=category,
        include_inactive=include_inactive,
    )
    return success_response(records)
