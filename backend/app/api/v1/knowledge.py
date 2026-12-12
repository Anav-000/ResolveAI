"""REST API endpoints for persistent organizational/sandbox knowledge, versioning, and contradiction resolution."""

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.cases import _require_permission, get_current_actor
from app.core.database import get_db
from app.core.identity import ActorContext
from app.schemas.cases import KnowledgeRecordDTO
from app.schemas.common import ApiResponse, success_response
from app.schemas.governance import (
    CreateKnowledgeRequest,
    FlagKnowledgeContradictionRequest,
    KnowledgeDetailDTO,
    KnowledgeVersionDTO,
    ProposeKnowledgeVersionRequest,
    ResolveKnowledgeContradictionRequest,
)
from app.services.case_service import list_knowledge_records
from app.services.knowledge_service import (
    approve_knowledge_version,
    create_knowledge_record,
    flag_knowledge_contradiction,
    get_knowledge_detail,
    propose_knowledge_version,
    resolve_knowledge_contradiction,
    to_knowledge_record_dto,
    to_knowledge_version_dto,
)

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


class ApproveKnowledgeVersionRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)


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


@router.get(
    "/{knowledge_id}",
    response_model=ApiResponse[KnowledgeDetailDTO],
    summary="Retrieve a knowledge record with all immutable historical versions",
)
def get_knowledge_record_detail(
    knowledge_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[KnowledgeDetailDTO]:
    _require_permission(actor, "knowledge:read")
    return success_response(get_knowledge_detail(db, knowledge_id))


@router.post(
    "",
    response_model=ApiResponse[KnowledgeRecordDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new knowledge record with immutable v1",
)
def create_knowledge_endpoint(
    payload: CreateKnowledgeRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[KnowledgeRecordDTO]:
    _require_permission(actor, "knowledge:propose")
    rec = create_knowledge_record(
        db,
        title=payload.title,
        category=payload.category,
        content=payload.content,
        source_provenance=payload.source_provenance,
        tags=payload.tags,
        is_sample_sandbox=payload.is_sample_sandbox,
        actor=actor,
    )
    db.commit()
    db.refresh(rec)
    return success_response(to_knowledge_record_dto(rec))


@router.post(
    "/{knowledge_id}/versions",
    response_model=ApiResponse[KnowledgeVersionDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Propose an immutable new version of an existing knowledge record without overwriting history",
)
def propose_knowledge_version_endpoint(
    knowledge_id: str,
    payload: ProposeKnowledgeVersionRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[KnowledgeVersionDTO]:
    _require_permission(actor, "knowledge:propose")
    ver = propose_knowledge_version(
        db,
        knowledge_id=knowledge_id,
        content=payload.content,
        source_provenance=payload.source_provenance,
        change_reason=payload.change_reason,
        actor=actor,
        auto_activate_if_authorized=False,
    )
    db.commit()
    db.refresh(ver)
    return success_response(to_knowledge_version_dto(ver))


@router.post(
    "/{knowledge_id}/contradictions",
    response_model=ApiResponse[KnowledgeRecordDTO],
    summary="Flag contradictory or outdated knowledge for human review",
)
def flag_knowledge_contradiction_endpoint(
    knowledge_id: str,
    payload: FlagKnowledgeContradictionRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[KnowledgeRecordDTO]:
    _require_permission(actor, "knowledge:propose")
    rec = flag_knowledge_contradiction(
        db,
        knowledge_id=knowledge_id,
        conflict_notes=payload.conflict_notes,
        actor=actor,
        conflicting_source=payload.conflicting_source,
    )
    db.commit()
    db.refresh(rec)
    return success_response(to_knowledge_record_dto(rec))


@router.post(
    "/{knowledge_id}/resolve",
    response_model=ApiResponse[KnowledgeRecordDTO],
    summary="Authorised human resolution of disputed or outdated knowledge",
)
def resolve_knowledge_endpoint(
    knowledge_id: str,
    payload: ResolveKnowledgeContradictionRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[KnowledgeRecordDTO]:
    _require_permission(actor, "knowledge:approve")
    rec = resolve_knowledge_contradiction(
        db,
        knowledge_id=knowledge_id,
        decision=payload.decision,
        resolution_notes=payload.resolution_notes,
        actor=actor,
        replacement_content=payload.replacement_content,
        source_provenance=payload.source_provenance,
    )
    db.commit()
    db.refresh(rec)
    return success_response(to_knowledge_record_dto(rec))


@router.post(
    "/{knowledge_id}/versions/{version_id}/approve",
    response_model=ApiResponse[KnowledgeRecordDTO],
    summary="Authorised activation of a proposed knowledge version",
)
def approve_knowledge_version_endpoint(
    knowledge_id: str,
    version_id: str,
    payload: ApproveKnowledgeVersionRequest | None = None,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[KnowledgeRecordDTO]:
    _require_permission(actor, "knowledge:approve")
    rec = approve_knowledge_version(
        db,
        knowledge_id=knowledge_id,
        version_id=version_id,
        actor=actor,
        notes=payload.notes if payload else None,
    )
    db.commit()
    db.refresh(rec)
    return success_response(to_knowledge_record_dto(rec))
