"""REST API endpoints for Phase 3 product discovery, versioned PRDs, conflicts, approvals, tickets, and actors."""

from fastapi import APIRouter, Body, Depends, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agent.orchestrator import AgentOrchestrator
from app.agent.provider import LLMProvider
from app.api.v1.cases import get_current_actor, get_llm_provider, _require_permission
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.identity import ActorContext, ROLE_PERMISSIONS, enforce_case_access
from app.models import Approval, Case, EngineeringTicket, ProductRequirement, RequirementConflict, Role, User
from app.models.enums import CaseStatus
from app.schemas.cases import CaseInteractionDTO
from app.schemas.common import ApiResponse, success_response
from app.schemas.product import (
    ApprovalDTO,
    EngineeringTicketDTO,
    GenerateTicketsItemInput,
    PRDApprovalDecisionRequest,
    ProductRequirementDetailDTO,
    ProductRequirementListItemDTO,
    RequirementConflictDTO,
    ResolveConflictRequest,
    TrustedActorDTO,
)
from app.services.case_service import (
    get_case_or_404,
    get_target_conversation,
    to_agent_run_dto,
    to_case_summary_dto,
    to_conversation_dto,
    to_message_dto,
)
from app.services.product_service import (
    decide_prd_approval,
    generate_tickets_for_approved_prd,
    get_or_create_product_requirement,
    list_product_requirements,
    resolve_requirement_conflict,
    to_approval_dto,
    to_conflict_dto,
    to_product_requirement_detail_dto,
    to_ticket_dto,
)
from app.services.workflow import validate_transition
from app.tools.registry import ToolRegistry

router = APIRouter(tags=["Product Management"])


class ApprovalGovernanceSummaryDTO(BaseModel):
    approvals: list[ApprovalDTO]
    unresolved_conflicts: list[RequirementConflictDTO]
    requirements: list[ProductRequirementListItemDTO]


class GenerateTicketsRequest(BaseModel):
    tickets: list[GenerateTicketsItemInput] | None = None


@router.get(
    "/actors",
    response_model=ApiResponse[list[TrustedActorDTO]],
    summary="List active authenticated team members (for ticket assignment / visibility)",
)
def list_trusted_actors(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[TrustedActorDTO]]:
    _require_permission(actor, "cases:read")
    rows = (
        db.query(User, Role)
        .join(Role, User.role_id == Role.id)
        .filter(User.is_active.is_(True))
        .order_by(Role.name.asc(), User.email.asc())
        .all()
    )
    items = [
        TrustedActorDTO(
            identity=user.email,
            display_name=user.display_name,
            role=role.name,
            can_approve_prd="cases:approve_prd" in ROLE_PERMISSIONS.get(role.name, frozenset()),
            can_resolve_conflict="cases:resolve_conflict" in ROLE_PERMISSIONS.get(role.name, frozenset()),
        )
        for user, role in rows
    ]
    return success_response(items)


def _can_see_case_id(db: Session, case_id: str, actor: ActorContext) -> bool:
    if actor.role == "admin":
        return True
    case = db.query(Case).filter(Case.id == case_id).one_or_none()
    if case is None:
        return True
    if getattr(case, "visibility", "team") != "restricted":
        return True
    return (
        case.requester_identity == actor.identity
        or getattr(case, "owner_identity", None) == actor.identity
    )


@router.get(
    "/prds",
    response_model=ApiResponse[list[ProductRequirementListItemDTO]],
    summary="List all persisted product requirements and latest PRD status",
)
def get_all_prds(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[ProductRequirementListItemDTO]]:
    _require_permission(actor, "cases:read")
    items = list_product_requirements(db)
    return success_response([item for item in items if _can_see_case_id(db, item.case_id, actor)])


@router.get(
    "/approvals",
    response_model=ApiResponse[ApprovalGovernanceSummaryDTO],
    summary="List PRD approvals, history, and unresolved requirement conflicts",
)
def get_approvals_overview(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[ApprovalGovernanceSummaryDTO]:
    _require_permission(actor, "cases:read")
    approvals = db.query(Approval).order_by(Approval.created_at.desc()).all()
    conflicts = (
        db.query(RequirementConflict)
        .filter(RequirementConflict.resolution_status == "unresolved")
        .order_by(RequirementConflict.created_at.desc())
        .all()
    )
    reqs = list_product_requirements(db)
    return success_response(
        ApprovalGovernanceSummaryDTO(
            approvals=[to_approval_dto(a) for a in approvals if _can_see_case_id(db, a.case_id, actor)],
            unresolved_conflicts=[to_conflict_dto(c) for c in conflicts if _can_see_case_id(db, c.case_id, actor)],
            requirements=[r for r in reqs if _can_see_case_id(db, r.case_id, actor)],
        )
    )


@router.get(
    "/tickets",
    response_model=ApiResponse[list[EngineeringTicketDTO]],
    summary="List generated engineering tickets across approved PRDs",
)
def get_all_tickets(
    case_id: str | None = None,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[EngineeringTicketDTO]]:
    _require_permission(actor, "cases:read")
    q = db.query(EngineeringTicket)
    if case_id:
        q = q.filter(EngineeringTicket.case_id == case_id)
    rows = q.order_by(EngineeringTicket.created_at.desc(), EngineeringTicket.ticket_key.asc()).all()
    return success_response([to_ticket_dto(t) for t in rows if _can_see_case_id(db, t.case_id, actor)])


@router.get(
    "/cases/{case_id}/product",
    response_model=ApiResponse[ProductRequirementDetailDTO | None],
    summary="Retrieve full product requirement, immutable PRD versions, decisions, conflicts, approvals, and tickets for a case",
)
def get_case_product_detail(
    case_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[ProductRequirementDetailDTO | None]:
    _require_permission(actor, "cases:read")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    return success_response(to_product_requirement_detail_dto(db, case_id))


@router.post(
    "/cases/{case_id}/product/start",
    response_model=ApiResponse[CaseInteractionDTO],
    summary="Start or resume autonomous product discovery, PRD drafting, or post-approval ticket generation",
)
def start_product_planning(
    case_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: LLMProvider = Depends(get_llm_provider),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[CaseInteractionDTO]:
    _require_permission(actor, "cases:run_agent")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    get_or_create_product_requirement(db, case=case, owner_identity=actor.identity)

    if case.status in (
        CaseStatus.SUBMITTED.value,
        CaseStatus.GATHERING_CONTEXT.value,
        CaseStatus.CLASSIFIED.value,
        CaseStatus.READY_FOR_PRODUCT_PLANNING.value,
        CaseStatus.AWAITING_USER.value,
    ):
        validated = validate_transition(
            case.status, CaseStatus.PRODUCT_DISCOVERY.value, initiated_by_llm=False
        )
        case.status = validated.value
    db.commit()

    conv = get_target_conversation(db, case_id=case.id)
    orchestrator = AgentOrchestrator(
        provider=provider, tool_registry=ToolRegistry(), settings=settings
    )
    outcome = orchestrator.run_turn(db=db, case=case, conversation_id=conv.id, actor=actor)
    db.refresh(conv)
    return success_response(
        CaseInteractionDTO(
            case=to_case_summary_dto(outcome.case),
            conversation=to_conversation_dto(db, conv),
            latest_run=to_agent_run_dto(db, outcome.agent_run),
            assistant_message=(
                to_message_dto(outcome.assistant_message)
                if outcome.assistant_message
                else None
            ),
            provider_error=None,
        )
    )


@router.post(
    "/cases/{case_id}/prd/versions/{version_id}/decision",
    response_model=ApiResponse[ApprovalDTO],
    summary="Explicit human stakeholder approval, change request, or rejection for a specific PRD version",
)
def decide_prd_version(
    case_id: str,
    version_id: str,
    payload: PRDApprovalDecisionRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[ApprovalDTO]:
    _require_permission(actor, "cases:approve_prd")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    req = (
        db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == case.id)
        .one_or_none()
    )
    if req is None:
        raise NotFoundError(message=f"No ProductRequirement found for case '{case_id}'")

    appr = decide_prd_approval(
        db,
        case=case,
        req=req,
        prd_version_id=version_id,
        decision=payload.decision,
        comments=payload.comments,
        actor=actor,
        expected_requirement_version=payload.expected_requirement_version,
    )
    db.commit()
    db.refresh(appr)
    return success_response(to_approval_dto(appr))


@router.post(
    "/cases/{case_id}/conflicts/{conflict_id}/resolve",
    response_model=ApiResponse[RequirementConflictDTO],
    summary="Authorised human resolution of a stakeholder requirement conflict",
)
def resolve_conflict_endpoint(
    case_id: str,
    conflict_id: str,
    payload: ResolveConflictRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[RequirementConflictDTO]:
    _require_permission(actor, "cases:resolve_conflict")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    req = (
        db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == case.id)
        .one_or_none()
    )
    if req is None:
        raise NotFoundError(message=f"No ProductRequirement found for case '{case_id}'")

    conflict, _new_dec = resolve_requirement_conflict(
        db,
        case=case,
        req=req,
        conflict_id=conflict_id,
        approved_resolution=payload.approved_resolution,
        actor=actor,
        supersede_existing_decision=payload.supersede_existing_decision,
        resolution_notes=payload.resolution_notes,
    )
    db.commit()
    db.refresh(conflict)
    return success_response(to_conflict_dto(conflict))


@router.post(
    "/cases/{case_id}/prd/versions/{version_id}/tickets/generate",
    response_model=ApiResponse[list[EngineeringTicketDTO]],
    status_code=status.HTTP_200_OK,
    summary="Generate engineering tickets from an approved, conflict-free PRD version (explicit payload or autonomous agent)",
)
def generate_tickets_endpoint(
    case_id: str,
    version_id: str,
    payload: GenerateTicketsRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: LLMProvider = Depends(get_llm_provider),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[EngineeringTicketDTO]]:
    _require_permission(actor, "cases:run_agent")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    req = (
        db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == case.id)
        .one_or_none()
    )
    if req is None:
        raise NotFoundError(message=f"No ProductRequirement found for case '{case_id}'")

    if payload and payload.tickets:
        tickets, _created = generate_tickets_for_approved_prd(
            db,
            case=case,
            req=req,
            prd_version_id=version_id,
            items=payload.tickets,
            actor_identity=actor.identity,
        )
        db.commit()
        return success_response([to_ticket_dto(t) for t in tickets])

    # Run deterministic precondition validation via empty check first, then trigger LLM ticket breakdown
    generate_tickets_for_approved_prd(
        db,
        case=case,
        req=req,
        prd_version_id=version_id,
        items=[],
        actor_identity=actor.identity,
    )
    conv = get_target_conversation(db, case_id=case.id)
    orchestrator = AgentOrchestrator(
        provider=provider, tool_registry=ToolRegistry(), settings=settings
    )
    orchestrator.run_turn(db=db, case=case, conversation_id=conv.id, actor=actor)
    rows = (
        db.query(EngineeringTicket)
        .filter(EngineeringTicket.prd_version_id == version_id)
        .order_by(EngineeringTicket.ticket_key.asc())
        .all()
    )
    return success_response([to_ticket_dto(t) for t in rows])
