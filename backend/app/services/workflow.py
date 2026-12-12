"""Validated case workflow state machine and transition enforcement."""

from app.core.exceptions import AppError
from app.models.enums import CaseClassification, CaseStatus

ALLOWED_TRANSITIONS: dict[CaseStatus, frozenset[CaseStatus]] = {
    CaseStatus.SUBMITTED: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.CLASSIFIED,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.READY_FOR_INVESTIGATION,
            CaseStatus.READY_FOR_PRODUCT_PLANNING,
            CaseStatus.BLOCKED,
            CaseStatus.ESCALATED,
        }
    ),
    CaseStatus.GATHERING_CONTEXT: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.CLASSIFIED,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.READY_FOR_INVESTIGATION,
            CaseStatus.READY_FOR_PRODUCT_PLANNING,
            CaseStatus.BLOCKED,
            CaseStatus.ESCALATED,
        }
    ),
    CaseStatus.AWAITING_USER: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.CLASSIFIED,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.READY_FOR_INVESTIGATION,
            CaseStatus.READY_FOR_PRODUCT_PLANNING,
            CaseStatus.BLOCKED,
            CaseStatus.ESCALATED,
        }
    ),
    CaseStatus.CLASSIFIED: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.CLASSIFIED,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.READY_FOR_INVESTIGATION,
            CaseStatus.READY_FOR_PRODUCT_PLANNING,
            CaseStatus.BLOCKED,
            CaseStatus.ESCALATED,
        }
    ),
    CaseStatus.AWAITING_HUMAN_REVIEW: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.CLASSIFIED,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.READY_FOR_INVESTIGATION,
            CaseStatus.READY_FOR_PRODUCT_PLANNING,
            CaseStatus.BLOCKED,
            CaseStatus.ESCALATED,
        }
    ),
    CaseStatus.READY_FOR_INVESTIGATION: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.CLASSIFIED,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.READY_FOR_INVESTIGATION,
            CaseStatus.READY_FOR_PRODUCT_PLANNING,
            CaseStatus.BLOCKED,
            CaseStatus.ESCALATED,
        }
    ),
    CaseStatus.READY_FOR_PRODUCT_PLANNING: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.CLASSIFIED,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.READY_FOR_INVESTIGATION,
            CaseStatus.READY_FOR_PRODUCT_PLANNING,
            CaseStatus.BLOCKED,
            CaseStatus.ESCALATED,
        }
    ),
    CaseStatus.BLOCKED: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.ESCALATED,
            CaseStatus.REOPENED,
        }
    ),
    CaseStatus.ESCALATED: frozenset(
        {
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.REOPENED,
        }
    ),
    CaseStatus.RESOLVED: frozenset({CaseStatus.REOPENED}),
    CaseStatus.REOPENED: frozenset(
        {
            CaseStatus.GATHERING_CONTEXT,
            CaseStatus.AWAITING_USER,
            CaseStatus.AWAITING_HUMAN_REVIEW,
            CaseStatus.CLASSIFIED,
        }
    ),
}

# Statuses the autonomous agent is strictly forbidden from setting directly in Phase 1.
LLM_FORBIDDEN_STATUSES: frozenset[CaseStatus] = frozenset({CaseStatus.RESOLVED})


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
            "Autonomous agent cannot directly mark a case as RESOLVED",
        )

    allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError(current.value, target.value)

    return target


def target_ready_status_for_classification(classification: str) -> CaseStatus:
    """Map a confirmed classification to its Phase 1 downstream ready state."""
    cls = CaseClassification(classification)
    if cls == CaseClassification.BUG:
        return CaseStatus.READY_FOR_INVESTIGATION
    if cls in (CaseClassification.NEW_FEATURE, CaseClassification.ENHANCEMENT):
        return CaseStatus.READY_FOR_PRODUCT_PLANNING
    if cls == CaseClassification.CONFIGURATION_OPERATIONAL:
        return CaseStatus.AWAITING_HUMAN_REVIEW
    if cls == CaseClassification.DUPLICATE:
        return CaseStatus.AWAITING_HUMAN_REVIEW
    return CaseStatus.GATHERING_CONTEXT
