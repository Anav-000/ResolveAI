"""Phase 4 governance services: ticket lifecycle, follow-ups, notifications, resolution validation, reopening, audit & observability."""

from datetime import datetime, timedelta, timezone
import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.identity import ActorContext
from app.core.logging import request_id_ctx
from app.models import (
    AgentFeedback,
    AgentRun,
    Approval,
    AuditEvent,
    Case,
    EngineeringInvestigation,
    EngineeringTicket,
    FollowUp,
    InAppNotification,
    KnowledgeRecord,
    PatchAttempt,
    RequirementConflict,
    ResolutionValidation,
    TicketStatusHistory,
    ToolExecutionRecord,
    User,
)
from app.models.base import utc_now
from app.models.enums import (
    CaseStatus,
    FollowUpStatus,
    KnowledgeCategory,
    KnowledgeStatus,
)
from app.schemas.governance import (
    AgentFeedbackDTO,
    AuditEventDTO,
    FollowUpDTO,
    FollowUpEvaluationResultDTO,
    InAppNotificationDTO,
    ObservabilitySummaryDTO,
    ResolutionValidationDTO,
    TicketDetailResponseDTO,
    TicketProgressNoteDTO,
    TicketStatusHistoryDTO,
)
from app.services.knowledge_service import create_knowledge_record
from app.services.workflow import validate_ticket_transition, validate_transition

_SECRET_KEYS = ("token", "secret", "password", "api_key", "authorization")


def _redact_dict(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: ("***REDACTED***" if any(sk in k.lower() for sk in _SECRET_KEYS) else _redact_dict(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_redact_dict(v) for v in obj]
    return obj


def _as_aware_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _record_audit(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | None,
    actor: ActorContext,
    previous_state: str | None = None,
    new_state: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditEvent(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_identity=actor.identity,
            previous_state=previous_state,
            new_state=new_state,
            details_json=json.dumps(_redact_dict(details or {}), default=str),
            request_id=request_id_ctx.get(),
        )
    )


def get_ticket_or_404(db: Session, ticket_id: str) -> EngineeringTicket:
    ticket = (
        db.query(EngineeringTicket)
        .filter(
            (EngineeringTicket.id == ticket_id)
            | (EngineeringTicket.ticket_key == ticket_id)
        )
        .one_or_none()
    )
    if ticket is None:
        raise NotFoundError(message=f"Engineering ticket '{ticket_id}' not found")
    return ticket


def to_ticket_history_dto(row: TicketStatusHistory) -> TicketStatusHistoryDTO:
    return TicketStatusHistoryDTO(
        id=row.id,
        ticket_id=row.ticket_id,
        from_status=None if row.previous_status == "none" else row.previous_status,
        to_status=row.new_status,
        changed_by_identity=row.actor_identity,
        reason=row.reason,
        created_at=row.created_at,
    )


def get_ticket_detail_dto(db: Session, ticket: EngineeringTicket) -> TicketDetailResponseDTO:
    notes: list[TicketProgressNoteDTO] = []
    if ticket.progress_notes_json:
        try:
            parsed = json.loads(ticket.progress_notes_json)
            if isinstance(parsed, list):
                for item in parsed:
                    if isinstance(item, dict) and item.get("note"):
                        notes.append(
                            TicketProgressNoteDTO(
                                author_identity=str(item.get("author_identity") or "system"),
                                note=str(item.get("note")),
                                created_at=str(item.get("created_at") or ""),
                            )
                        )
        except json.JSONDecodeError:
            pass
    blocked_ids: list[str] = []
    if ticket.blocked_by_ticket_ids_json:
        try:
            parsed = json.loads(ticket.blocked_by_ticket_ids_json)
            if isinstance(parsed, list):
                blocked_ids = [str(x) for x in parsed]
        except json.JSONDecodeError:
            pass
    hist = (
        db.query(TicketStatusHistory)
        .filter(TicketStatusHistory.ticket_id == ticket.id)
        .order_by(TicketStatusHistory.created_at.asc())
        .all()
    )
    return TicketDetailResponseDTO(
        ticket_id=ticket.id,
        ticket_key=ticket.ticket_key,
        title=ticket.title,
        status=ticket.status,
        owner_identity=ticket.owner_identity,
        assignee_id=ticket.assignee_id,
        due_at=ticket.due_at,
        blocked_by_ticket_ids=blocked_ids,
        progress_notes=notes,
        completion_evidence=ticket.completion_evidence,
        blocker_info=ticket.blocker_info,
        history=[to_ticket_history_dto(h) for h in hist],
    )


def assign_ticket(
    db: Session,
    *,
    ticket: EngineeringTicket,
    owner_identity: str,
    actor: ActorContext,
    due_at: datetime | None = None,
    reason: str | None = None,
) -> EngineeringTicket:
    user = (
        db.query(User)
        .filter(User.email == owner_identity.strip(), User.is_active.is_(True))
        .one_or_none()
    )
    if user is None:
        raise AppError(
            message=f"Active internal user '{owner_identity}' not found; external engineer assignment is not configured.",
            code="INVALID_ASSIGNEE",
            status_code=422,
        )

    prev_status = ticket.status
    ticket.owner_identity = user.email
    ticket.assignee_id = user.id
    ticket.assigned_role = user.role.name if user.role else ticket.assigned_role
    if due_at is not None:
        ticket.due_at = due_at

    if prev_status in ("open", "ready", "reopened"):
        ticket.status = "assigned"
        db.add(
            TicketStatusHistory(
                ticket_id=ticket.id,
                case_id=ticket.case_id,
                previous_status=prev_status,
                new_status="assigned",
                actor_identity=actor.identity,
                reason=reason or f"Assigned to {user.email}",
            )
        )

    _record_audit(
        db,
        action="ticket.assigned",
        entity_type="engineering_ticket",
        entity_id=ticket.id,
        actor=actor,
        previous_state=prev_status,
        new_state=ticket.status,
        details={
            "ticket_key": ticket.ticket_key,
            "owner_identity": user.email,
            "due_at": due_at.isoformat() if due_at else None,
        },
    )
    return ticket


def transition_ticket_status(
    db: Session,
    *,
    ticket: EngineeringTicket,
    target_status: str,
    reason: str,
    actor: ActorContext,
    completion_evidence: str | None = None,
    blocker_info: str | None = None,
) -> EngineeringTicket:
    prev_status = ticket.status
    validated = validate_ticket_transition(prev_status, target_status)

    if validated == "blocked" and not (
        (blocker_info and blocker_info.strip()) or ticket.blocker_info
    ):
        raise AppError(
            message="blocker_info is required when marking a ticket blocked",
            code="BLOCKER_INFO_REQUIRED",
            status_code=422,
        )

    if validated == "completed":
        blocked_ids: list[str] = []
        if ticket.blocked_by_ticket_ids_json:
            try:
                parsed = json.loads(ticket.blocked_by_ticket_ids_json)
                if isinstance(parsed, list):
                    blocked_ids = [str(x) for x in parsed]
            except json.JSONDecodeError:
                pass
        if blocked_ids:
            blocking_rows = (
                db.query(EngineeringTicket)
                .filter(
                    EngineeringTicket.id.in_(blocked_ids)
                    | EngineeringTicket.ticket_key.in_(blocked_ids)
                )
                .all()
            )
            unresolved_blockers = [
                b.ticket_key
                for b in blocking_rows
                if b.status not in ("completed", "cancelled")
            ]
            if unresolved_blockers:
                raise AppError(
                    message=f"Cannot complete ticket {ticket.ticket_key} while dependency ticket(s) remain unresolved: {', '.join(unresolved_blockers)}",
                    code="UNRESOLVED_TICKET_DEPENDENCY",
                    status_code=409,
                    details={"unresolved_dependencies": unresolved_blockers},
                )
        final_evidence = (
            completion_evidence.strip()
            if completion_evidence and completion_evidence.strip()
            else ticket.completion_evidence
        )
        if not final_evidence:
            raise AppError(
                message="Completion evidence is required to mark an engineering ticket completed",
                code="COMPLETION_EVIDENCE_REQUIRED",
                status_code=422,
            )
        ticket.completion_evidence = final_evidence

    if blocker_info is not None:
        ticket.blocker_info = blocker_info.strip() or None
    elif validated in ("in_progress", "in_review", "completed"):
        ticket.blocker_info = None

    ticket.status = validated
    db.add(
        TicketStatusHistory(
            ticket_id=ticket.id,
            case_id=ticket.case_id,
            previous_status=prev_status,
            new_status=validated,
            actor_identity=actor.identity,
            reason=reason.strip(),
        )
    )
    _record_audit(
        db,
        action="ticket.status_changed",
        entity_type="engineering_ticket",
        entity_id=ticket.id,
        actor=actor,
        previous_state=prev_status,
        new_state=validated,
        details={"ticket_key": ticket.ticket_key, "reason": reason.strip()},
    )
    return ticket


def add_ticket_progress(
    db: Session,
    *,
    ticket: EngineeringTicket,
    note: str,
    actor: ActorContext,
    blocker_info: str | None = None,
    blocked_by_ticket_ids: list[str] | None = None,
) -> EngineeringTicket:
    notes: list[dict[str, Any]] = []
    if ticket.progress_notes_json:
        try:
            parsed = json.loads(ticket.progress_notes_json)
            if isinstance(parsed, list):
                notes = parsed
        except json.JSONDecodeError:
            pass
    notes.append(
        {
            "author_identity": actor.identity,
            "note": note.strip(),
            "created_at": utc_now().isoformat(),
        }
    )
    ticket.progress_notes_json = json.dumps(notes)

    if blocked_by_ticket_ids is not None:
        cleaned: list[str] = []
        for ref in blocked_by_ticket_ids:
            dep = get_ticket_or_404(db, ref)
            if dep.id == ticket.id:
                raise AppError(
                    message="A ticket cannot depend on itself",
                    code="INVALID_DEPENDENCY",
                    status_code=422,
                )
            cleaned.append(dep.id)
        ticket.blocked_by_ticket_ids_json = json.dumps(cleaned)

    if blocker_info is not None:
        ticket.blocker_info = blocker_info.strip() or None

    _record_audit(
        db,
        action="ticket.progress_updated",
        entity_type="engineering_ticket",
        entity_id=ticket.id,
        actor=actor,
        details={"ticket_key": ticket.ticket_key, "note": note.strip()[:200]},
    )
    return ticket


def to_follow_up_dto(row: FollowUp) -> FollowUpDTO:
    return FollowUpDTO(
        id=row.id,
        case_id=row.case_id,
        ticket_id=row.ticket_id,
        responsible_identity=row.responsible_identity,
        reason=row.reason,
        follow_up_type=row.follow_up_type,
        due_at=row.due_at,
        status=row.status,
        reminder_count=row.reminder_count,
        escalation_threshold=row.escalation_threshold,
        last_notified_at=row.last_notified_at,
        resolution_notes=row.resolution_notes,
        acknowledged_at=row.updated_at if row.acknowledged_by_identity else None,
        resolved_at=row.updated_at if row.resolved_by_identity else None,
        created_by_identity=row.acknowledged_by_identity or row.resolved_by_identity or "system",
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_notification_dto(row: InAppNotification) -> InAppNotificationDTO:
    return InAppNotificationDTO(
        id=row.id,
        follow_up_id=row.follow_up_id,
        case_id=row.case_id,
        recipient_identity=row.recipient_identity,
        title=row.title,
        message=row.message,
        severity=row.severity,
        is_read=row.is_read,
        read_at=row.acknowledged_at,
        created_at=row.created_at,
    )


def create_follow_up(
    db: Session,
    *,
    case_id: str | None,
    ticket_id: str | None,
    responsible_identity: str,
    reason: str,
    follow_up_type: str,
    actor: ActorContext,
    due_at: datetime | None = None,
    due_in_hours: int | None = 24,
    escalation_threshold: int = 3,
) -> FollowUp:
    if not case_id and not ticket_id:
        raise AppError(
            message="Follow-up must reference either case_id or ticket_id",
            code="INVALID_FOLLOWUP",
            status_code=422,
        )
    resolved_case_id = case_id
    resolved_ticket_id = None
    if ticket_id:
        t = get_ticket_or_404(db, ticket_id)
        resolved_ticket_id = t.id
        resolved_case_id = resolved_case_id or t.case_id
    if resolved_case_id:
        c = db.query(Case).filter(Case.id == resolved_case_id).one_or_none()
        if c is None:
            raise NotFoundError(message=f"Case '{resolved_case_id}' not found")

    target_due = due_at or (utc_now() + timedelta(hours=due_in_hours if due_in_hours is not None else 24))
    fu = FollowUp(
        case_id=resolved_case_id,
        ticket_id=resolved_ticket_id,
        responsible_identity=responsible_identity.strip(),
        reason=reason.strip(),
        follow_up_type=follow_up_type.strip(),
        due_at=target_due,
        status=FollowUpStatus.PENDING.value,
        reminder_count=0,
        escalation_threshold=max(1, escalation_threshold),
    )
    db.add(fu)
    db.flush()
    _record_audit(
        db,
        action="followup.created",
        entity_type="follow_up",
        entity_id=fu.id,
        actor=actor,
        new_state=fu.status,
        details={
            "case_id": fu.case_id,
            "ticket_id": fu.ticket_id,
            "responsible": fu.responsible_identity,
            "follow_up_type": fu.follow_up_type,
        },
    )
    return fu


def evaluate_due_follow_ups(
    db: Session,
    *,
    as_of: datetime | None = None,
) -> FollowUpEvaluationResultDTO:
    """
    Evaluate due follow-ups deterministically at `as_of` (or current UTC time).
    Enforces idempotent `dedup_key` reminders and bounded escalation.
    """
    now = _as_aware_utc(as_of) if as_of else utc_now()
    rows = (
        db.query(FollowUp)
        .filter(
            FollowUp.status.in_(
                [
                    FollowUpStatus.PENDING.value,
                    FollowUpStatus.REMINDED.value,
                ]
            )
        )
        .all()
    )
    due_checked = 0
    notifications_created = 0
    escalated_count = 0

    for row in rows:
        if _as_aware_utc(row.due_at) > now:
            continue
        due_checked += 1

        if row.reminder_count >= row.escalation_threshold:
            dedup_key = f"followup:{row.id}:escalated"
            exists = (
                db.query(InAppNotification)
                .filter(InAppNotification.dedup_key == dedup_key)
                .one_or_none()
            )
            if exists is None:
                db.add(
                    InAppNotification(
                        follow_up_id=row.id,
                        case_id=row.case_id,
                        recipient_identity=row.responsible_identity,
                        title=f"Follow-up escalated ({row.follow_up_type})",
                        message=f"Overdue item reached {row.reminder_count} reminder(s): {row.reason}",
                        severity="escalation",
                        dedup_key=dedup_key,
                    )
                )
                notifications_created += 1
            row.status = FollowUpStatus.ESCALATED.value
            row.last_notified_at = now
            escalated_count += 1
            continue

        # Bounded single step per evaluation + exact hour bucket / reminder index dedup
        next_step = row.reminder_count + 1
        dedup_key = f"followup:{row.id}:reminder:{next_step}"
        exists = (
            db.query(InAppNotification)
            .filter(InAppNotification.dedup_key == dedup_key)
            .one_or_none()
        )
        if exists is None:
            db.add(
                InAppNotification(
                    follow_up_id=row.id,
                    case_id=row.case_id,
                    recipient_identity=row.responsible_identity,
                    title=f"Action needed: {row.follow_up_type.replace('_', ' ')}",
                    message=f"Reminder #{next_step}: {row.reason}",
                    severity="warning" if next_step > 1 else "info",
                    dedup_key=dedup_key,
                )
            )
            notifications_created += 1
            row.reminder_count = next_step
            row.last_notified_at = now
            if row.reminder_count >= row.escalation_threshold:
                row.status = FollowUpStatus.ESCALATED.value
                escalated_count += 1
            else:
                row.status = FollowUpStatus.REMINDED.value

    return FollowUpEvaluationResultDTO(
        evaluated_at=now,
        due_checked=due_checked,
        notifications_created=notifications_created,
        escalated_count=escalated_count,
    )


def acknowledge_follow_up(
    db: Session,
    *,
    follow_up_id: str,
    actor: ActorContext,
    notes: str | None = None,
) -> FollowUp:
    row = db.query(FollowUp).filter(FollowUp.id == follow_up_id).one_or_none()
    if row is None:
        raise NotFoundError(message=f"Follow-up '{follow_up_id}' not found")
    if (
        row.responsible_identity != actor.identity
        and "cases:admin" not in actor.permissions
        and "followups:evaluate" not in actor.permissions
    ):
        raise AppError(
            message="Only the responsible stakeholder or an authorized manager can acknowledge this follow-up",
            code="FORBIDDEN",
            status_code=403,
        )
    prev = row.status
    row.status = FollowUpStatus.ACKNOWLEDGED.value
    row.acknowledged_by_identity = actor.identity
    if notes:
        row.resolution_notes = notes.strip()
    _record_audit(
        db,
        action="followup.acknowledged",
        entity_type="follow_up",
        entity_id=row.id,
        actor=actor,
        previous_state=prev,
        new_state=row.status,
        details={"notes": notes},
    )
    return row


def resolve_follow_up(
    db: Session,
    *,
    follow_up_id: str,
    actor: ActorContext,
    notes: str | None = None,
) -> FollowUp:
    row = db.query(FollowUp).filter(FollowUp.id == follow_up_id).one_or_none()
    if row is None:
        raise NotFoundError(message=f"Follow-up '{follow_up_id}' not found")
    prev = row.status
    row.status = FollowUpStatus.RESOLVED.value
    row.resolved_by_identity = actor.identity
    if notes:
        row.resolution_notes = notes.strip()
    _record_audit(
        db,
        action="followup.resolved",
        entity_type="follow_up",
        entity_id=row.id,
        actor=actor,
        previous_state=prev,
        new_state=row.status,
        details={"notes": notes},
    )
    return row


def to_resolution_validation_dto(row: ResolutionValidation) -> ResolutionValidationDTO:
    evidence_summary: str | None = None
    try:
        parsed = json.loads(row.completion_evidence_ids_json or "[]")
        if isinstance(parsed, list) and parsed:
            evidence_summary = ", ".join(str(x) for x in parsed)
    except json.JSONDecodeError:
        evidence_summary = row.completion_evidence_ids_json
    return ResolutionValidationDTO(
        id=row.id,
        case_id=row.case_id,
        requested_by_identity=row.requested_by_identity,
        expected_outcome=row.expected_outcomes,
        observed_outcome=row.observed_outcomes,
        completion_evidence=evidence_summary,
        is_sandbox_validation=row.is_sandbox_only,
        status=row.validation_status,
        validator_identity=row.validator_identity,
        validation_notes=row.validation_notes,
        validated_at=row.validated_at,
        created_at=row.created_at,
    )


def request_resolution_validation(
    db: Session,
    *,
    case: Case,
    expected_outcome: str,
    observed_outcome: str,
    completion_evidence: str,
    is_sandbox_validation: bool,
    actor: ActorContext,
) -> ResolutionValidation:
    """Create a pending human resolution validation gate without closing the case prematurely."""
    if case.status == CaseStatus.RESOLVED.value:
        raise AppError(
            message="Case is already resolved; reopen it before requesting re-validation",
            code="CASE_ALREADY_RESOLVED",
            status_code=409,
        )
    # Prevent closing/requesting validation if a material requirement conflict remains open
    open_conflicts = (
        db.query(RequirementConflict)
        .filter(
            RequirementConflict.case_id == case.id,
            RequirementConflict.resolution_status == "unresolved",
            RequirementConflict.severity == "material",
        )
        .count()
    )
    if open_conflicts > 0:
        raise AppError(
            message="Cannot request resolution validation while material requirement conflicts remain unresolved",
            code="UNRESOLVED_CONFLICTS",
            status_code=409,
        )

    prev_status = case.status
    case.status = validate_transition(
        prev_status,
        CaseStatus.AWAITING_RESOLUTION_VALIDATION.value,
        initiated_by_llm=False,
    ).value
    case.resolution_status = "pending_validation"

    rv = ResolutionValidation(
        case_id=case.id,
        requested_by_identity=actor.identity,
        expected_outcomes=expected_outcome.strip(),
        observed_outcomes=observed_outcome.strip(),
        completion_evidence_ids_json=json.dumps([completion_evidence.strip()]),
        is_sandbox_only=is_sandbox_validation,
        validation_status="pending",
    )
    db.add(rv)
    db.flush()

    db.add(
        FollowUp(
            case_id=case.id,
            responsible_identity=case.requester_identity,
            reason=f"Validate resolution for {case.reference_code}: {observed_outcome.strip()[:180]}",
            follow_up_type="resolution_validation",
            due_at=utc_now() + timedelta(hours=24),
            status=FollowUpStatus.PENDING.value,
        )
    )
    _record_audit(
        db,
        action="case.resolution_validation_requested",
        entity_type="case",
        entity_id=case.id,
        actor=actor,
        previous_state=prev_status,
        new_state=case.status,
        details={"validation_id": rv.id, "is_sandbox_validation": is_sandbox_validation},
    )
    return rv


def decide_resolution_validation(
    db: Session,
    *,
    case: Case,
    validation_id: str,
    decision: str,
    validation_notes: str,
    actor: ActorContext,
    observed_outcome: str | None = None,
    publish_approved_learning: bool = False,
) -> tuple[ResolutionValidation, KnowledgeRecord | None]:
    """
    Human validation gate: only accepted human validation transitions a case to RESOLVED.
    On acceptance, extracts a reusable resolution summary into versioned knowledge for continuous learning.
    """
    rv = (
        db.query(ResolutionValidation)
        .filter(
            ResolutionValidation.id == validation_id,
            ResolutionValidation.case_id == case.id,
        )
        .one_or_none()
    )
    if rv is None:
        raise NotFoundError(message=f"Resolution validation '{validation_id}' not found")
    if rv.validation_status != "pending":
        raise AppError(
            message=f"Validation '{validation_id}' has already been decided ({rv.validation_status})",
            code="VALIDATION_ALREADY_DECIDED",
            status_code=409,
        )

    prev_case_status = case.status
    if observed_outcome:
        rv.observed_outcomes = observed_outcome.strip()
    rv.validator_identity = actor.identity
    rv.validation_notes = validation_notes.strip()
    rv.validated_at = utc_now()

    learning_record: KnowledgeRecord | None = None
    if decision == "accepted":
        rv.validation_status = "accepted"
        case.status = validate_transition(
            prev_case_status, CaseStatus.RESOLVED.value, initiated_by_llm=False
        ).value
        case.resolution_status = "validated_sandbox" if rv.is_sandbox_only else "validated"
        case.resolved_by_identity = actor.identity
        case.resolved_at = utc_now()

        # Close open validation follow-ups on acceptance
        pending_fus = (
            db.query(FollowUp)
            .filter(
                FollowUp.case_id == case.id,
                FollowUp.follow_up_type == "resolution_validation",
                FollowUp.status != FollowUpStatus.RESOLVED.value,
            )
            .all()
        )
        for fu in pending_fus:
            fu.status = FollowUpStatus.RESOLVED.value
            fu.resolved_by_identity = actor.identity
            fu.resolution_notes = f"Validated and closed by {actor.identity}"

        inv = (
            db.query(EngineeringInvestigation)
            .filter(EngineeringInvestigation.case_id == case.id)
            .order_by(EngineeringInvestigation.created_at.desc())
            .first()
        )
        summary_lines = [
            f"Historical Resolution for {case.reference_code}: {case.title}",
            f"Classification: {case.current_classification}",
            f"Problem Statement: {case.original_request}",
        ]
        if inv and inv.root_cause_hypothesis:
            summary_lines.append(f"Root Cause: {inv.root_cause_hypothesis}")
        if case.context_summary:
            summary_lines.append(f"Context Summary: {case.context_summary}")
        summary_lines.append(f"Validated Outcome ({'sandbox' if rv.is_sandbox_only else 'verified'}): {rv.observed_outcomes or rv.expected_outcomes}")
        summary_lines.append(f"Evidence: {rv.completion_evidence_ids_json}")
        summary_lines.append(f"Validator Notes ({actor.identity}): {rv.validation_notes}")

        can_publish = publish_approved_learning and ("knowledge:approve" in actor.permissions)
        learning_record = create_knowledge_record(
            db,
            title=f"Resolved Case {case.reference_code}: {case.title[:80]}",
            category=KnowledgeCategory.HISTORICAL_CASE.value
            if case.current_classification == "bug"
            else KnowledgeCategory.OPERATIONAL_DECISION.value,
            content="\n".join(summary_lines),
            source_provenance=f"case:{case.reference_code}|validation:{rv.id}",
            tags=["resolved-case", case.current_classification, case.reference_code.lower()],
            is_sample_sandbox=rv.is_sandbox_only,
            actor=actor,
            initial_status=(
                KnowledgeStatus.ACTIVE.value if can_publish else KnowledgeStatus.PROPOSED.value
            ),
        )
    else:
        rv.validation_status = "rejected"
        case.status = validate_transition(
            prev_case_status, CaseStatus.REOPENED.value, initiated_by_llm=False
        ).value
        case.resolution_status = "rejected"

    _record_audit(
        db,
        action=f"case.resolution_{decision}",
        entity_type="case",
        entity_id=case.id,
        actor=actor,
        previous_state=prev_case_status,
        new_state=case.status,
        details={
            "validation_id": rv.id,
            "learning_record_id": learning_record.id if learning_record else None,
        },
    )
    return rv, learning_record


def reopen_case(
    db: Session,
    *,
    case: Case,
    reason: str,
    actor: ActorContext,
    create_follow_up_flag: bool = True,
) -> Case:
    prev_status = case.status
    case.status = validate_transition(
        prev_status, CaseStatus.REOPENED.value, initiated_by_llm=False
    ).value
    case.resolution_status = "reopened"
    if create_follow_up_flag:
        db.add(
            FollowUp(
                case_id=case.id,
                responsible_identity=case.owner_identity or case.requester_identity,
                reason=f"Reopened {case.reference_code}: {reason.strip()}",
                follow_up_type="reopened_case",
                due_at=utc_now() + timedelta(hours=12),
                status=FollowUpStatus.PENDING.value,
            )
        )
    _record_audit(
        db,
        action="case.reopened",
        entity_type="case",
        entity_id=case.id,
        actor=actor,
        previous_state=prev_status,
        new_state=case.status,
        details={"reason": reason.strip()},
    )
    return case


def record_agent_feedback(
    db: Session,
    *,
    case: Case,
    rating: str,
    comment: str,
    actor: ActorContext,
    message_id: str | None = None,
) -> AgentFeedback:
    fb = AgentFeedback(
        case_id=case.id,
        agent_run_id=None,
        author_identity=actor.identity,
        rating=rating,
        comment=comment.strip(),
    )
    db.add(fb)
    db.flush()
    _record_audit(
        db,
        action="agent.feedback_recorded",
        entity_type="agent_feedback",
        entity_id=fb.id,
        actor=actor,
        details={"case_id": case.id, "rating": rating},
    )
    return fb


def to_feedback_dto(row: AgentFeedback) -> AgentFeedbackDTO:
    return AgentFeedbackDTO(
        id=row.id,
        case_id=row.case_id,
        message_id=row.agent_run_id,
        author_identity=row.author_identity,
        rating=row.rating,
        comment=row.comment,
        created_at=row.created_at,
    )


def list_audit_events(
    db: Session,
    *,
    entity_id: str | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    actor_identity: str | None = None,
    limit: int = 100,
) -> list[AuditEventDTO]:
    q = db.query(AuditEvent)
    if entity_id:
        q = q.filter(AuditEvent.entity_id == entity_id)
    if action:
        q = q.filter(AuditEvent.action.contains(action))
    if entity_type:
        q = q.filter(AuditEvent.entity_type == entity_type)
    if actor_identity:
        q = q.filter(AuditEvent.actor_identity == actor_identity)
    rows = q.order_by(AuditEvent.created_at.desc()).limit(min(max(limit, 1), 300)).all()
    dtos: list[AuditEventDTO] = []
    for r in rows:
        details: dict[str, Any] | None = None
        if r.details_json:
            try:
                parsed = json.loads(r.details_json)
                if isinstance(parsed, dict):
                    details = _redact_dict(parsed)
            except json.JSONDecodeError:
                details = {"raw": str(r.details_json)[:300]}
        dtos.append(
            AuditEventDTO(
                id=r.id,
                action=r.action,
                entity_type=r.entity_type,
                entity_id=r.entity_id,
                actor_identity=r.actor_identity,
                previous_state=r.previous_state,
                new_state=r.new_state,
                agent_run_id=r.agent_run_id,
                details=details,
                request_id=r.request_id,
                created_at=r.created_at,
            )
        )
    return dtos


def get_observability_summary(db: Session) -> ObservabilitySummaryDTO:
    now = utc_now()
    total_cases = db.query(Case).count()
    open_tickets = (
        db.query(EngineeringTicket)
        .filter(EngineeringTicket.status.notin_(["completed", "cancelled"]))
        .count()
    )
    blocked_tickets = (
        db.query(EngineeringTicket)
        .filter(EngineeringTicket.status == "blocked")
        .count()
    )
    pending_fus = (
        db.query(FollowUp)
        .filter(FollowUp.status != FollowUpStatus.RESOLVED.value)
        .all()
    )
    overdue_follow_ups = sum(1 for f in pending_fus if _as_aware_utc(f.due_at) <= now)
    open_conflicts = (
        db.query(RequirementConflict)
        .filter(RequirementConflict.resolution_status == "unresolved")
        .count()
    )
    pending_approvals = (
        db.query(Approval)
        .filter(Approval.status == "pending")
        .count()
    )
    disputed_knowledge = (
        db.query(KnowledgeRecord)
        .filter(KnowledgeRecord.status == KnowledgeStatus.DISPUTED.value)
        .count()
    )
    proposed_knowledge = (
        db.query(KnowledgeRecord)
        .filter(KnowledgeRecord.status == KnowledgeStatus.PROPOSED.value)
        .count()
    )
    runs = db.query(AgentRun).all()
    runs_total = len(runs)
    runs_completed = sum(1 for r in runs if r.status == "completed")
    runs_failed = sum(1 for r in runs if r.status == "failed")
    total_tokens = sum((r.total_tokens or 0) for r in runs)
    latencies = [float(r.latency_ms) for r in runs if r.latency_ms is not None]
    avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else None
    tool_executions_total = db.query(ToolExecutionRecord).count()
    patches_passed = (
        db.query(PatchAttempt)
        .filter(PatchAttempt.validation_status == "validated", PatchAttempt.rollback_status == "not_needed")
        .count()
    )
    patches_failed = (
        db.query(PatchAttempt)
        .filter(PatchAttempt.rollback_status == "rolled_back")
        .count()
    )
    return ObservabilitySummaryDTO(
        total_cases=total_cases,
        open_tickets=open_tickets,
        blocked_tickets=blocked_tickets,
        overdue_follow_ups=overdue_follow_ups,
        pending_follow_ups=len(pending_fus),
        open_conflicts=open_conflicts,
        pending_approvals=pending_approvals,
        disputed_knowledge=disputed_knowledge,
        proposed_knowledge=proposed_knowledge,
        agent_runs_total=runs_total,
        agent_runs_completed=runs_completed,
        agent_runs_failed=runs_failed,
        total_tokens_consumed=total_tokens,
        avg_provider_latency_ms=avg_latency,
        tool_executions_total=tool_executions_total,
        patches_passed=patches_passed,
        patches_failed=patches_failed,
    )
