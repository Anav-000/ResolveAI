"""Validated case workflow state machine and transition enforcement."""

from app.core.exceptions import AppError
from app.models.enums import CaseClassification, CaseStatus

ENGINEERING_STATES: frozenset[CaseStatus] = frozenset(
    {
        CaseStatus.READY_FOR_INVESTIGATION,
        CaseStatus.INVESTIGATING,
        CaseStatus.REPRODUCED,
        CaseStatus.PATCH_PROPOSED,
        CaseStatus.TESTING,
        CaseStatus.TEST_FAILED,
        CaseStatus.RETRYING,
        CaseStatus.AWAITING_ENGINEERING_REVIEW,
        CaseStatus.PR_CREATED,
        CaseStatus.ESCALATED,
    }
)

PRODUCT_STATES: frozenset[CaseStatus] = frozenset(
    {
        CaseStatus.READY_FOR_PRODUCT_PLANNING,
        CaseStatus.PRODUCT_DISCOVERY,
        CaseStatus.PRD_DRAFTED,
        CaseStatus.REQUIREMENT_CONFLICT,
        CaseStatus.AWAITING_STAKEHOLDER_APPROVAL,
        CaseStatus.PRD_APPROVED,
        CaseStatus.TICKETS_CREATED,
        CaseStatus.CHANGES_REQUESTED,
    }
)

ACTIVE_TRIAGE_AND_ENG_TARGETS: frozenset[CaseStatus] = frozenset(
    {
        CaseStatus.GATHERING_CONTEXT,
        CaseStatus.CLASSIFIED,
        CaseStatus.AWAITING_USER,
        CaseStatus.AWAITING_HUMAN_REVIEW,
        CaseStatus.READY_FOR_INVESTIGATION,
        CaseStatus.READY_FOR_PRODUCT_PLANNING,
        CaseStatus.INVESTIGATING,
        CaseStatus.REPRODUCED,
        CaseStatus.PATCH_PROPOSED,
        CaseStatus.TESTING,
        CaseStatus.TEST_FAILED,
        CaseStatus.RETRYING,
        CaseStatus.AWAITING_ENGINEERING_REVIEW,
        CaseStatus.PR_CREATED,
        CaseStatus.AWAITING_RESOLUTION_VALIDATION,
        CaseStatus.PRODUCT_DISCOVERY,
        CaseStatus.PRD_DRAFTED,
        CaseStatus.REQUIREMENT_CONFLICT,
        CaseStatus.AWAITING_STAKEHOLDER_APPROVAL,
        CaseStatus.PRD_APPROVED,
        CaseStatus.TICKETS_CREATED,
        CaseStatus.CHANGES_REQUESTED,
        CaseStatus.BLOCKED,
        CaseStatus.ESCALATED,
    }
)

ALLOWED_TRANSITIONS: dict[CaseStatus, frozenset[CaseStatus]] = {
    CaseStatus.SUBMITTED: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.GATHERING_CONTEXT: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.AWAITING_USER: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.CLASSIFIED: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.AWAITING_HUMAN_REVIEW: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.READY_FOR_INVESTIGATION: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.READY_FOR_PRODUCT_PLANNING: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.INVESTIGATING: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.REPRODUCED: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.PATCH_PROPOSED: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.TESTING: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.TEST_FAILED: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.RETRYING: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.AWAITING_ENGINEERING_REVIEW: frozenset(
        {
            CaseStatus.AWAITING_ENGINEERING_REVIEW,
            CaseStatus.PR_CREATED,
            CaseStatus.AWAITING_RESOLUTION_VALIDATION,
            CaseStatus.INVESTIGATING,
            CaseStatus.ESCALATED,
            CaseStatus.RESOLVED,
            CaseStatus.REOPENED,
        }
    ),
    CaseStatus.PR_CREATED: frozenset(
        {
            CaseStatus.PR_CREATED,
            CaseStatus.AWAITING_ENGINEERING_REVIEW,
            CaseStatus.AWAITING_RESOLUTION_VALIDATION,
            CaseStatus.RESOLVED,
            CaseStatus.REOPENED,
            CaseStatus.ESCALATED,
        }
    ),
    CaseStatus.PRODUCT_DISCOVERY: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.PRD_DRAFTED: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.REQUIREMENT_CONFLICT: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.AWAITING_STAKEHOLDER_APPROVAL: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.CHANGES_REQUESTED: ACTIVE_TRIAGE_AND_ENG_TARGETS,
    CaseStatus.PRD_APPROVED: frozenset(
        {
            CaseStatus.PRD_APPROVED,
            CaseStatus.TICKETS_CREATED,
            CaseStatus.PRD_DRAFTED,
            CaseStatus.REQUIREMENT_CONFLICT,
            CaseStatus.AWAITING_STAKEHOLDER_APPROVAL,
            CaseStatus.CHANGES_REQUESTED,
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.REOPENED,
        }
    ),
    CaseStatus.TICKETS_CREATED: frozenset(
        {
            CaseStatus.TICKETS_CREATED,
            CaseStatus.PRD_APPROVED,
            CaseStatus.PRD_DRAFTED,
            CaseStatus.REQUIREMENT_CONFLICT,
            CaseStatus.CHANGES_REQUESTED,
            CaseStatus.AWAITING_RESOLUTION_VALIDATION,
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.RESOLVED,
            CaseStatus.REOPENED,
        }
    ),
    CaseStatus.AWAITING_RESOLUTION_VALIDATION: frozenset(
        {
            CaseStatus.AWAITING_RESOLUTION_VALIDATION,
            CaseStatus.RESOLVED,
            CaseStatus.REOPENED,
            CaseStatus.INVESTIGATING,
            CaseStatus.PRODUCT_DISCOVERY,
            CaseStatus.ESCALATED,
        }
    ),
    CaseStatus.BLOCKED: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.INVESTIGATING,
            CaseStatus.ESCALATED,
            CaseStatus.REOPENED,
        }
    ),
    CaseStatus.ESCALATED: frozenset(
        {
            CaseStatus.ESCALATED,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.INVESTIGATING,
            CaseStatus.REOPENED,
        }
    ),
    CaseStatus.RESOLVED: frozenset({CaseStatus.REOPENED}),
    CaseStatus.REOPENED: ACTIVE_TRIAGE_AND_ENG_TARGETS,
}

# Statuses the autonomous agent is strictly forbidden from setting directly.
LLM_FORBIDDEN_STATUSES: frozenset[CaseStatus] = frozenset(
    {
        CaseStatus.RESOLVED,
        CaseStatus.PR_CREATED,
        CaseStatus.PRD_APPROVED,
        CaseStatus.TICKETS_CREATED,
    }
)


class InvalidStateTransitionError(AppError):
    """Raised when a workflow state transition violates state machine rules."""

    def __init__(self, current: str, target: str, reason: str | None = None) -> None:
        detail = f" ({reason})" if reason else ""
        super().__init__(
            message=f"Invalid state transition from '{current}' to '{target}'{detail}",
            code="INVALID_STATE_TRANSITION",
            status_code=409,
            details={"current_status": current, "target_status": target, "reason": reason},
        )


def validate_transition(
    current_status: str,
    target_status: str,
    *,
    initiated_by_llm: bool = False,
) -> CaseStatus:
    """Validate and return the target CaseStatus if transition is permitted."""
    try:
        current = CaseStatus(current_status)
        target = CaseStatus(target_status)
    except ValueError as exc:
        raise InvalidStateTransitionError(
            current_status, target_status, "Unknown workflow status"
        ) from exc

    if initiated_by_llm and target in LLM_FORBIDDEN_STATUSES:
        raise InvalidStateTransitionError(
            current.value,
            target.value,
            f"Autonomous agent cannot directly mark a case as {target.value.upper()}",
        )

    allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError(current.value, target.value)

    return target


def target_ready_status_for_classification(classification: str) -> CaseStatus:
    """Map a confirmed classification to its downstream ready state."""
    cls = CaseClassification(classification)
    if cls == CaseClassification.BUG:
        return CaseStatus.READY_FOR_INVESTIGATION
    if cls in (CaseClassification.NEW_FEATURE, CaseClassification.ENHANCEMENT):
        return CaseStatus.READY_FOR_PRODUCT_PLANNING
    if cls in (CaseClassification.CONFIGURATION_OPERATIONAL, CaseClassification.DUPLICATE):
        return CaseStatus.AWAITING_HUMAN_REVIEW
    return CaseStatus.GATHERING_CONTEXT


ALLOWED_TICKET_TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"open", "assigned", "in_progress", "blocked", "in_review", "cancelled"}),
    "ready": frozenset({"ready", "open", "assigned", "in_progress", "blocked", "in_review", "cancelled"}),
    "assigned": frozenset({"assigned", "in_progress", "blocked", "in_review", "completed", "cancelled"}),
    "in_progress": frozenset({"in_progress", "blocked", "in_review", "completed", "cancelled"}),
    "blocked": frozenset({"blocked", "assigned", "in_progress", "cancelled"}),
    "in_review": frozenset({"in_review", "completed", "in_progress", "blocked", "cancelled"}),
    "completed": frozenset({"completed", "reopened"}),
    "cancelled": frozenset({"cancelled", "reopened"}),
    "reopened": frozenset({"reopened", "assigned", "in_progress", "blocked", "cancelled"}),
}


def validate_ticket_transition(current_status: str, target_status: str) -> str:
    """Validate and return normalized target ticket status."""
    cur = (current_status or "open").strip().lower()
    tgt = (target_status or "").strip().lower()
    if cur == "ready":
        cur = "open"
    if tgt not in ALLOWED_TICKET_TRANSITIONS:
        raise InvalidStateTransitionError(current_status, target_status, "Unknown ticket status")
    allowed = ALLOWED_TICKET_TRANSITIONS.get(cur, frozenset())
    if tgt not in allowed:
        raise InvalidStateTransitionError(current_status, target_status, "Disallowed ticket lifecycle transition")
    return tgt
