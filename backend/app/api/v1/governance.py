"""REST API endpoints for Phase 4 ticket ownership, follow-ups, notifications, resolution validation, audit, and observability."""

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.v1.auth import get_authenticated_actor
from app.api.v1.cases import _require_permission
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.identity import ActorContext, enforce_case_access
from app.models import (
    AgentFeedback,
    Case,
    EngineeringTicket,
    FollowUp,
    InAppNotification,
    ResolutionValidation,
)
from app.models.base import utc_now
from app.models.enums import FollowUpStatus
from app.schemas.common import ApiResponse, success_response
from app.schemas.governance import (
    AgentFeedbackDTO,
    AgentFeedbackRequest,
    AssignTicketRequest,
    AuditEventDTO,
    CreateFollowUpRequest,
    DecideValidationRequest,
    EvaluateFollowUpsRequest,
    FollowUpActionRequest,
    FollowUpDTO,
    FollowUpEvaluationResultDTO,
    InAppNotificationDTO,
    ObservabilitySummaryDTO,
    ReopenCaseRequest,
    RequestValidationRequest,
    ResolutionValidationDTO,
    TicketDetailResponseDTO,
    TicketProgressRequest,
    UpdateTicketStatusRequest,
)
from app.schemas.product import EngineeringTicketDTO
from app.services.case_service import get_case_or_404
from app.services.governance_service import (
    acknowledge_follow_up,
    add_ticket_progress,
    assign_ticket,
    create_follow_up,
    decide_resolution_validation,
    evaluate_due_follow_ups,
    get_observability_summary,
    get_ticket_detail_dto,
    get_ticket_or_404,
    list_audit_events,
    record_agent_feedback,
    reopen_case,
    request_resolution_validation,
    resolve_follow_up,
    to_feedback_dto,
    to_follow_up_dto,
    to_notification_dto,
    to_resolution_validation_dto,
    transition_ticket_status,
)
from app.services.product_service import to_ticket_dto

router = APIRouter(tags=["Governance, Ownership & Knowledge"])


class CaseResolutionOverviewDTO(BaseModel):
    validations: list[ResolutionValidationDTO]
    follow_ups: list[FollowUpDTO]
    feedback: list[AgentFeedbackDTO]


def _enforce_ticket_case_access(
    db: Session, *, ticket: EngineeringTicket, actor: ActorContext
) -> Case:
    case = get_case_or_404(db, ticket.case_id)
    enforce_case_access(db, case=case, actor=actor)
    return case


@router.get(
    "/tickets/{ticket_id}",
    response_model=ApiResponse[TicketDetailResponseDTO],
    summary="Get engineering ticket ownership, dependencies, progress notes, and status history",
)
def get_ticket_detail(
    ticket_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[TicketDetailResponseDTO]:
    _require_permission(actor, "cases:read")
    ticket = get_ticket_or_404(db, ticket_id)
    _enforce_ticket_case_access(db, ticket=ticket, actor=actor)
    return success_response(get_ticket_detail_dto(db, ticket))


@router.post(
    "/tickets/{ticket_id}/assign",
    response_model=ApiResponse[EngineeringTicketDTO],
    summary="Assign an engineering ticket to an active internal owner",
)
def assign_ticket_endpoint(
    ticket_id: str,
    payload: AssignTicketRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[EngineeringTicketDTO]:
    _require_permission(actor, "tickets:assign")
    ticket = get_ticket_or_404(db, ticket_id)
    _enforce_ticket_case_access(db, ticket=ticket, actor=actor)
    assign_ticket(
        db,
        ticket=ticket,
        owner_identity=payload.owner_identity,
        actor=actor,
        due_at=payload.due_at,
        reason=payload.reason,
    )
    db.commit()
    db.refresh(ticket)
    return success_response(to_ticket_dto(ticket))


@router.post(
    "/tickets/{ticket_id}/status",
    response_model=ApiResponse[EngineeringTicketDTO],
    summary="Transition an engineering ticket lifecycle state with dependency and evidence enforcement",
)
def transition_ticket_endpoint(
    ticket_id: str,
    payload: UpdateTicketStatusRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[EngineeringTicketDTO]:
    _require_permission(actor, "tickets:update")
    ticket = get_ticket_or_404(db, ticket_id)
    _enforce_ticket_case_access(db, ticket=ticket, actor=actor)
    transition_ticket_status(
        db,
        ticket=ticket,
        target_status=payload.status,
        reason=payload.reason,
        actor=actor,
        completion_evidence=payload.completion_evidence,
        blocker_info=payload.blocker_info,
    )
    db.commit()
    db.refresh(ticket)
    return success_response(to_ticket_dto(ticket))


@router.post(
    "/tickets/{ticket_id}/progress",
    response_model=ApiResponse[EngineeringTicketDTO],
    summary="Record a ticket progress update, blocker detail, or dependency link",
)
def update_ticket_progress_endpoint(
    ticket_id: str,
    payload: TicketProgressRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[EngineeringTicketDTO]:
    _require_permission(actor, "tickets:update")
    ticket = get_ticket_or_404(db, ticket_id)
    _enforce_ticket_case_access(db, ticket=ticket, actor=actor)
    add_ticket_progress(
        db,
        ticket=ticket,
        note=payload.note,
        actor=actor,
        blocker_info=payload.blocker_info,
        blocked_by_ticket_ids=payload.blocked_by_ticket_ids,
    )
    db.commit()
    db.refresh(ticket)
    return success_response(to_ticket_dto(ticket))


@router.get(
    "/followups",
    response_model=ApiResponse[list[FollowUpDTO]],
    summary="List follow-up reminders with optional filtering",
)
def list_followups(
    case_id: str | None = Query(default=None),
    responsible_identity: str | None = Query(default=None),
    followup_status: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[list[FollowUpDTO]]:
    _require_permission(actor, "cases:read")
    q = db.query(FollowUp)
    if case_id:
        case = get_case_or_404(db, case_id)
        enforce_case_access(db, case=case, actor=actor)
        q = q.filter(FollowUp.case_id == case_id)
    if responsible_identity:
        q = q.filter(FollowUp.responsible_identity == responsible_identity)
    if followup_status:
        q = q.filter(FollowUp.status == followup_status)
    rows = q.order_by(FollowUp.due_at.asc()).all()
    if not case_id and actor.role != "admin":
        filtered: list[FollowUp] = []
        for r in rows:
            if not r.case_id:
                filtered.append(r)
                continue
            c = db.query(Case).filter(Case.id == r.case_id).one_or_none()
            if (
                c is None
                or c.visibility != "restricted"
                or c.requester_identity == actor.identity
                or c.owner_identity == actor.identity
            ):
                filtered.append(r)
        rows = filtered
    return success_response([to_follow_up_dto(r) for r in rows])


@router.post(
    "/followups",
    response_model=ApiResponse[FollowUpDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Create a tracked follow-up reminder for a case or ticket",
)
def create_followup_endpoint(
    payload: CreateFollowUpRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[FollowUpDTO]:
    _require_permission(actor, "followups:manage")
    if payload.case_id:
        case = get_case_or_404(db, payload.case_id)
        enforce_case_access(db, case=case, actor=actor)
    fu = create_follow_up(
        db,
        case_id=payload.case_id,
        ticket_id=payload.ticket_id,
        responsible_identity=payload.responsible_identity,
        reason=payload.reason,
        follow_up_type=payload.follow_up_type,
        actor=actor,
        due_at=payload.due_at,
        due_in_hours=payload.due_in_hours,
        escalation_threshold=payload.escalation_threshold,
    )
    db.commit()
    db.refresh(fu)
    return success_response(to_follow_up_dto(fu))


@router.post(
    "/followups/evaluate",
    response_model=ApiResponse[FollowUpEvaluationResultDTO],
    summary="Evaluate due follow-ups now (supports deterministic clock via `as_of`)",
)
def evaluate_followups_endpoint(
    payload: EvaluateFollowUpsRequest | None = None,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[FollowUpEvaluationResultDTO]:
    _require_permission(actor, "followups:evaluate")
    result = evaluate_due_follow_ups(db, as_of=payload.as_of if payload else None)
    db.commit()
    return success_response(result)


@router.post(
    "/followups/{follow_up_id}/acknowledge",
    response_model=ApiResponse[FollowUpDTO],
    summary="Acknowledge a pending or escalated follow-up reminder",
)
def acknowledge_followup_endpoint(
    follow_up_id: str,
    payload: FollowUpActionRequest | None = None,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[FollowUpDTO]:
    _require_permission(actor, "cases:read")
    fu = acknowledge_follow_up(
        db,
        follow_up_id=follow_up_id,
        actor=actor,
        notes=payload.notes if payload else None,
    )
    db.commit()
    db.refresh(fu)
    return success_response(to_follow_up_dto(fu))


@router.post(
    "/followups/{follow_up_id}/resolve",
    response_model=ApiResponse[FollowUpDTO],
    summary="Resolve a follow-up item",
)
def resolve_followup_endpoint(
    follow_up_id: str,
    payload: FollowUpActionRequest | None = None,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[FollowUpDTO]:
    _require_permission(actor, "cases:comment")
    fu = resolve_follow_up(
        db,
        follow_up_id=follow_up_id,
        actor=actor,
        notes=payload.notes if payload else None,
    )
    db.commit()
    db.refresh(fu)
    return success_response(to_follow_up_dto(fu))


@router.get(
    "/notifications",
    response_model=ApiResponse[list[InAppNotificationDTO]],
    summary="List persisted in-app follow-up notifications for the authenticated user (or all for admin)",
)
def list_notifications_endpoint(
    unread_only: bool = Query(default=False),
    all_recipients: bool = Query(default=False),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[list[InAppNotificationDTO]]:
    _require_permission(actor, "cases:read")
    q = db.query(InAppNotification)
    if not (all_recipients and ("cases:admin" in actor.permissions or "followups:evaluate" in actor.permissions)):
        q = q.filter(InAppNotification.recipient_identity == actor.identity)
    if unread_only:
        q = q.filter(InAppNotification.is_read.is_(False))
    rows = q.order_by(InAppNotification.created_at.desc()).limit(100).all()
    return success_response([to_notification_dto(r) for r in rows])


@router.post(
    "/notifications/{notification_id}/read",
    response_model=ApiResponse[InAppNotificationDTO],
    summary="Mark an in-app notification as read",
)
def mark_notification_read_endpoint(
    notification_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[InAppNotificationDTO]:
    _require_permission(actor, "cases:read")
    notif = db.query(InAppNotification).filter(InAppNotification.id == notification_id).one_or_none()
    if notif is None:
        raise NotFoundError(message=f"Notification '{notification_id}' not found")
    if notif.recipient_identity != actor.identity and "cases:admin" not in actor.permissions:
        raise NotFoundError(message=f"Notification '{notification_id}' not found")
    notif.is_read = True
    notif.acknowledged_at = utc_now()
    db.commit()
    db.refresh(notif)
    return success_response(to_notification_dto(notif))


@router.get(
    "/cases/{case_id}/resolution",
    response_model=ApiResponse[CaseResolutionOverviewDTO],
    summary="List resolution validations, case follow-ups, and user feedback",
)
def get_case_resolution_overview(
    case_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[CaseResolutionOverviewDTO]:
    _require_permission(actor, "cases:read")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    vals = (
        db.query(ResolutionValidation)
        .filter(ResolutionValidation.case_id == case.id)
        .order_by(ResolutionValidation.created_at.desc())
        .all()
    )
    fus = (
        db.query(FollowUp)
        .filter(FollowUp.case_id == case.id)
        .order_by(FollowUp.due_at.asc())
        .all()
    )
    fbs = (
        db.query(AgentFeedback)
        .filter(AgentFeedback.case_id == case.id)
        .order_by(AgentFeedback.created_at.desc())
        .all()
    )
    return success_response(
        CaseResolutionOverviewDTO(
            validations=[to_resolution_validation_dto(v) for v in vals],
            follow_ups=[to_follow_up_dto(f) for f in fus],
            feedback=[to_feedback_dto(fb) for fb in fbs],
        )
    )


@router.post(
    "/cases/{case_id}/resolution/validate-request",
    response_model=ApiResponse[ResolutionValidationDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Submit completion evidence and request human resolution validation",
)
def request_resolution_validation_endpoint(
    case_id: str,
    payload: RequestValidationRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[ResolutionValidationDTO]:
    _require_permission(actor, "resolution:request")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    rv = request_resolution_validation(
        db,
        case=case,
        expected_outcome=payload.expected_outcome,
        observed_outcome=payload.observed_outcome,
        completion_evidence=payload.completion_evidence,
        is_sandbox_validation=payload.is_sandbox_validation,
        actor=actor,
    )
    db.commit()
    db.refresh(rv)
    return success_response(to_resolution_validation_dto(rv))


@router.post(
    "/cases/{case_id}/resolution/{validation_id}/decide",
    response_model=ApiResponse[ResolutionValidationDTO],
    summary="Human accept or reject resolution validation (required to mark a case RESOLVED)",
)
def decide_resolution_validation_endpoint(
    case_id: str,
    validation_id: str,
    payload: DecideValidationRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[ResolutionValidationDTO]:
    _require_permission(actor, "resolution:validate")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    rv, _learning = decide_resolution_validation(
        db,
        case=case,
        validation_id=validation_id,
        decision=payload.decision,
        validation_notes=payload.validation_notes,
        actor=actor,
        observed_outcome=payload.observed_outcome,
        publish_approved_learning=payload.publish_approved_learning,
    )
    db.commit()
    db.refresh(rv)
    return success_response(to_resolution_validation_dto(rv))


@router.post(
    "/cases/{case_id}/reopen",
    response_model=ApiResponse[dict],
    summary="Reopen a resolved case while preserving prior investigation, PRD, and audit history",
)
def reopen_case_endpoint(
    case_id: str,
    payload: ReopenCaseRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[dict]:
    _require_permission(actor, "cases:reopen")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    reopen_case(
        db,
        case=case,
        reason=payload.reason,
        actor=actor,
        create_follow_up_flag=payload.create_follow_up,
    )
    db.commit()
    db.refresh(case)
    return success_response(
        {"case_id": case.id, "reference_code": case.reference_code, "status": case.status}
    )


@router.post(
    "/cases/{case_id}/feedback",
    response_model=ApiResponse[AgentFeedbackDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Record user feedback on an agent response or proposed resolution",
)
def submit_feedback_endpoint(
    case_id: str,
    payload: AgentFeedbackRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[AgentFeedbackDTO]:
    _require_permission(actor, "cases:comment")
    case = get_case_or_404(db, case_id)
    enforce_case_access(db, case=case, actor=actor)
    fb = record_agent_feedback(
        db,
        case=case,
        rating=payload.rating,
        comment=payload.comment,
        actor=actor,
        message_id=payload.message_id,
    )
    db.commit()
    db.refresh(fb)
    return success_response(to_feedback_dto(fb))


@router.get(
    "/audit-events",
    response_model=ApiResponse[list[AuditEventDTO]],
    summary="List persisted audit events with secret redaction and optional filters",
)
def get_audit_events_endpoint(
    entity_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    actor_identity: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[list[AuditEventDTO]]:
    _require_permission(actor, "cases:read")
    events = list_audit_events(
        db,
        entity_id=entity_id,
        action=action,
        entity_type=entity_type,
        actor_identity=actor_identity,
        limit=limit,
    )
    return success_response(events)


@router.get(
    "/observability/summary",
    response_model=ApiResponse[ObservabilitySummaryDTO],
    summary="Retrieve real database-derived operational, AI run, token, and governance metrics",
)
def get_observability_summary_endpoint(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_authenticated_actor),
) -> ApiResponse[ObservabilitySummaryDTO]:
    _require_permission(actor, "cases:read")
    return success_response(get_observability_summary(db))
