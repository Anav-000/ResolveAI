"""Pydantic v2 schemas for Phase 4 ticket lifecycle, follow-ups, knowledge versioning, resolution validation, audit, and observability."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.cases import KnowledgeRecordDTO


class TicketProgressNoteDTO(BaseModel):
    author_identity: str
    note: str
    created_at: str


class TicketStatusHistoryDTO(BaseModel):
    id: str
    ticket_id: str
    from_status: str | None = None
    to_status: str
    changed_by_identity: str
    reason: str | None = None
    created_at: datetime


class AssignTicketRequest(BaseModel):
    owner_identity: str = Field(min_length=2, max_length=255)
    due_at: datetime | None = None
    reason: str | None = Field(default=None, max_length=500)


class UpdateTicketStatusRequest(BaseModel):
    status: Literal[
        "open",
        "assigned",
        "in_progress",
        "blocked",
        "in_review",
        "completed",
        "cancelled",
        "reopened",
    ]
    reason: str = Field(min_length=3, max_length=1000)
    completion_evidence: str | None = Field(default=None, max_length=3000)
    blocker_info: str | None = Field(default=None, max_length=1000)


class TicketProgressRequest(BaseModel):
    note: str = Field(min_length=3, max_length=2000)
    blocker_info: str | None = Field(default=None, max_length=1000)
    blocked_by_ticket_ids: list[str] | None = None


class TicketDetailResponseDTO(BaseModel):
    ticket_id: str
    ticket_key: str
    title: str
    status: str
    owner_identity: str | None = None
    assignee_id: str | None = None
    due_at: datetime | None = None
    blocked_by_ticket_ids: list[str] = Field(default_factory=list)
    progress_notes: list[TicketProgressNoteDTO] = Field(default_factory=list)
    completion_evidence: str | None = None
    blocker_info: str | None = None
    history: list[TicketStatusHistoryDTO] = Field(default_factory=list)


class FollowUpDTO(BaseModel):
    id: str
    case_id: str | None = None
    ticket_id: str | None = None
    responsible_identity: str
    reason: str
    follow_up_type: str
    due_at: datetime
    status: str
    reminder_count: int
    escalation_threshold: int
    last_notified_at: datetime | None = None
    resolution_notes: str | None = None
    acknowledged_at: datetime | None = None
    resolved_at: datetime | None = None
    created_by_identity: str
    created_at: datetime
    updated_at: datetime


class InAppNotificationDTO(BaseModel):
    id: str
    follow_up_id: str | None = None
    case_id: str | None = None
    recipient_identity: str
    title: str
    message: str
    severity: str
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class CreateFollowUpRequest(BaseModel):
    case_id: str | None = None
    ticket_id: str | None = None
    responsible_identity: str = Field(min_length=2, max_length=255)
    reason: str = Field(min_length=5, max_length=1000)
    follow_up_type: str = Field(default="general", min_length=2, max_length=64)
    due_at: datetime | None = None
    due_in_hours: int | None = Field(default=24, ge=0, le=720)
    escalation_threshold: int = Field(default=3, ge=1, le=20)


class FollowUpActionRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)


class EvaluateFollowUpsRequest(BaseModel):
    as_of: datetime | None = None


class FollowUpEvaluationResultDTO(BaseModel):
    evaluated_at: datetime
    due_checked: int
    notifications_created: int
    escalated_count: int


class KnowledgeVersionDTO(BaseModel):
    id: str
    knowledge_record_id: str
    version_number: int
    content: str
    source_provenance: str
    author_identity: str
    effective_date: datetime
    verification_status: str
    previous_version_id: str | None = None
    status: str
    change_reason: str | None = None
    created_at: datetime


class KnowledgeDetailDTO(BaseModel):
    record: KnowledgeRecordDTO
    versions: list[KnowledgeVersionDTO] = Field(default_factory=list)


class CreateKnowledgeRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    category: str = Field(min_length=2, max_length=64)
    content: str = Field(min_length=10, max_length=10000)
    source_provenance: str = Field(min_length=3, max_length=255)
    tags: list[str] = Field(default_factory=list, max_length=20)
    is_sample_sandbox: bool = False


class ProposeKnowledgeVersionRequest(BaseModel):
    content: str = Field(min_length=10, max_length=10000)
    source_provenance: str = Field(min_length=3, max_length=255)
    change_reason: str = Field(min_length=5, max_length=1000)


class FlagKnowledgeContradictionRequest(BaseModel):
    conflict_notes: str = Field(min_length=5, max_length=2000)
    conflicting_source: str | None = Field(default=None, max_length=255)


class ResolveKnowledgeContradictionRequest(BaseModel):
    decision: Literal["approve_current", "mark_outdated", "replace_content"]
    resolution_notes: str = Field(min_length=5, max_length=1000)
    replacement_content: str | None = Field(default=None, max_length=10000)
    source_provenance: str | None = Field(default=None, max_length=255)


class ResolutionValidationDTO(BaseModel):
    id: str
    case_id: str
    requested_by_identity: str
    expected_outcome: str
    observed_outcome: str | None = None
    completion_evidence: str | None = None
    is_sandbox_validation: bool
    status: str
    validator_identity: str | None = None
    validation_notes: str | None = None
    validated_at: datetime | None = None
    created_at: datetime


class RequestValidationRequest(BaseModel):
    expected_outcome: str = Field(min_length=5, max_length=3000)
    observed_outcome: str = Field(min_length=5, max_length=3000)
    completion_evidence: str = Field(min_length=5, max_length=3000)
    is_sandbox_validation: bool = True


class DecideValidationRequest(BaseModel):
    decision: Literal["accepted", "rejected"]
    observed_outcome: str | None = Field(default=None, max_length=3000)
    validation_notes: str = Field(min_length=3, max_length=2000)
    publish_approved_learning: bool = False


class ReopenCaseRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)
    create_follow_up: bool = True


class AgentFeedbackRequest(BaseModel):
    rating: Literal["helpful", "needs_improvement", "incorrect"]
    comment: str = Field(min_length=3, max_length=2000)
    message_id: str | None = None


class AgentFeedbackDTO(BaseModel):
    id: str
    case_id: str
    message_id: str | None = None
    author_identity: str
    rating: str
    comment: str
    created_at: datetime


class AuditEventDTO(BaseModel):
    id: str
    action: str
    entity_type: str
    entity_id: str | None = None
    actor_identity: str | None = None
    previous_state: str | None = None
    new_state: str | None = None
    agent_run_id: str | None = None
    details: dict[str, Any] | None = None
    request_id: str | None = None
    created_at: datetime


class ObservabilitySummaryDTO(BaseModel):
    total_cases: int
    open_tickets: int
    blocked_tickets: int
    overdue_follow_ups: int
    pending_follow_ups: int
    open_conflicts: int
    pending_approvals: int
    disputed_knowledge: int
    proposed_knowledge: int
    agent_runs_total: int
    agent_runs_completed: int
    agent_runs_failed: int
    total_tokens_consumed: int
    avg_provider_latency_ms: float | None = None
    tool_executions_total: int
    patches_passed: int
    patches_failed: int
