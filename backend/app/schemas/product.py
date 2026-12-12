"""Phase 3 validated Pydantic schemas for structured PRDs, decisions, conflicts, approvals, and tickets."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AlternativeOptionSpec(BaseModel):
    option: str = Field(min_length=3, max_length=500)
    pros: list[str] = Field(min_length=1, max_length=10)
    cons: list[str] = Field(min_length=1, max_length=10)
    recommended: bool = False


class AcceptanceCriterionSpec(BaseModel):
    id: str = Field(min_length=2, max_length=32)
    criterion: str = Field(min_length=8, max_length=600)
    verification_method: str = Field(min_length=3, max_length=300)


class MetricSpec(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    value_or_target: str = Field(min_length=1, max_length=200)
    source_type: Literal["user_provided", "proposed_target", "unknown"]
    measurement_method: str = Field(min_length=3, max_length=300)


class StructuredPRDSchema(BaseModel):
    """Canonical validated schema covering all required assignment PRD sections."""

    executive_summary: str = Field(min_length=15, max_length=2000)
    business_problem: str = Field(min_length=15, max_length=2000)
    affected_users: list[str] = Field(min_length=1, max_length=20)
    current_workflow: str = Field(min_length=15, max_length=2500)
    business_impact: str = Field(min_length=10, max_length=2000)
    goals: list[str] = Field(min_length=1, max_length=20)
    non_goals: list[str] = Field(default_factory=list, max_length=20)
    existing_capabilities: list[str] = Field(min_length=1, max_length=20)
    proposed_solution: str = Field(min_length=15, max_length=3000)
    alternative_solutions: list[AlternativeOptionSpec] = Field(min_length=1, max_length=10)
    rationale_and_tradeoffs: str = Field(min_length=15, max_length=2000)
    functional_requirements: list[str] = Field(min_length=1, max_length=30)
    non_functional_requirements: list[str] = Field(min_length=1, max_length=25)
    dependencies: list[str] = Field(default_factory=list, max_length=20)
    constraints: list[str] = Field(default_factory=list, max_length=20)
    edge_cases: list[str] = Field(min_length=1, max_length=25)
    risks: list[str] = Field(default_factory=list, max_length=20)
    acceptance_criteria: list[AcceptanceCriterionSpec] = Field(min_length=1, max_length=25)
    success_metrics: list[MetricSpec] = Field(min_length=1, max_length=15)
    baseline_metrics: list[MetricSpec] = Field(default_factory=list, max_length=15)
    open_questions: list[str] = Field(default_factory=list, max_length=20)
    agreed_decisions: list[str] = Field(default_factory=list, max_length=30)
    evidence_references: list[str] = Field(min_length=1, max_length=40)
    unresolved_material_gaps: list[str] = Field(default_factory=list, max_length=15)

    @field_validator("baseline_metrics")
    @classmethod
    def baseline_must_not_claim_proposed_target(cls, items: list[MetricSpec]) -> list[MetricSpec]:
        for m in items:
            if m.source_type == "proposed_target":
                raise ValueError(
                    "baseline_metrics entries must have source_type 'user_provided' or 'unknown', not 'proposed_target'"
                )
        return items


class PRDVersionDTO(BaseModel):
    id: str
    requirement_id: str
    case_id: str
    version_number: int
    previous_version_id: str | None = None
    content: StructuredPRDSchema
    change_summary: str
    author_identity: str
    supporting_evidence_ids: list[str]
    approval_status: str
    has_unresolved_material_gaps: bool
    created_at: datetime


class RequirementDecisionDTO(BaseModel):
    id: str
    requirement_id: str
    case_id: str
    prd_version_id: str | None = None
    statement: str
    category: str
    stakeholder_identity: str
    source_message_id: str | None = None
    supporting_evidence_ids: list[str]
    status: str
    superseded_by_decision_id: str | None = None
    created_at: datetime


class RequirementConflictDTO(BaseModel):
    id: str
    requirement_id: str
    prd_version_id: str | None = None
    case_id: str
    existing_decision_id: str | None = None
    existing_statement: str
    conflicting_statement: str
    stakeholder_a_identity: str
    stakeholder_b_identity: str
    source_message_a_id: str | None = None
    source_message_b_id: str | None = None
    explanation: str
    business_implications: str
    technical_implications: str
    resolution_options: list[str]
    severity: str
    resolution_status: str
    approved_resolution: str | None = None
    resolution_author_identity: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime


class ApprovalDTO(BaseModel):
    id: str
    requirement_id: str
    prd_version_id: str
    case_id: str
    required_role: str
    status: str
    decision_comments: str | None = None
    requested_by_identity: str
    approver_identity: str | None = None
    decided_at: datetime | None = None
    created_at: datetime


class TicketProgressNoteDTO(BaseModel):
    author_identity: str
    note: str
    created_at: str


class EngineeringTicketDTO(BaseModel):
    id: str
    case_id: str
    requirement_id: str
    prd_version_id: str
    ticket_key: str
    title: str
    description: str
    scope: str
    acceptance_criteria: list[str]
    dependencies: list[str]
    edge_cases: list[str]
    priority: str
    assigned_role: str
    status: str
    blocker_info: str | None = None
    owner_identity: str | None = None
    assignee_id: str | None = None
    due_at: datetime | None = None
    blocked_by_ticket_ids: list[str] = Field(default_factory=list)
    progress_notes: list[TicketProgressNoteDTO] = Field(default_factory=list)
    completion_evidence: str | None = None
    investigation_id: str | None = None
    created_at: datetime
    updated_at: datetime


class ProductRequirementDetailDTO(BaseModel):
    id: str
    case_id: str
    title: str
    business_objective: str
    current_version_number: int
    current_version_id: str | None = None
    owner_identity: str
    stakeholder_identities: list[str]
    status: str
    version: int
    created_at: datetime
    updated_at: datetime
    prd_versions: list[PRDVersionDTO] = Field(default_factory=list)
    decisions: list[RequirementDecisionDTO] = Field(default_factory=list)
    conflicts: list[RequirementConflictDTO] = Field(default_factory=list)
    approvals: list[ApprovalDTO] = Field(default_factory=list)
    tickets: list[EngineeringTicketDTO] = Field(default_factory=list)


class ProductRequirementListItemDTO(BaseModel):
    id: str
    case_id: str
    case_reference_code: str
    title: str
    business_objective: str
    current_version_number: int
    current_version_id: str | None = None
    latest_approval_status: str | None = None
    unresolved_conflicts_count: int
    tickets_count: int
    status: str
    updated_at: datetime


class TrustedActorDTO(BaseModel):
    identity: str
    display_name: str
    role: str
    can_approve_prd: bool
    can_resolve_conflict: bool


class PRDApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected", "changes_requested"]
    comments: str = Field(min_length=3, max_length=2000)
    expected_requirement_version: int | None = None


class ResolveConflictRequest(BaseModel):
    approved_resolution: str = Field(min_length=5, max_length=2000)
    supersede_existing_decision: bool = True
    resolution_notes: str | None = Field(default=None, max_length=1000)


class GenerateTicketsItemInput(BaseModel):
    title: str = Field(min_length=5, max_length=255)
    description: str = Field(min_length=15, max_length=3000)
    scope: str = Field(min_length=5, max_length=1000)
    acceptance_criteria: list[str] = Field(min_length=1, max_length=15)
    dependencies: list[str] = Field(default_factory=list, max_length=15)
    edge_cases: list[str] = Field(default_factory=list, max_length=15)
    priority: Literal["low", "medium", "high", "critical"] = "medium"
