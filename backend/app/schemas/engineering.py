"""Pydantic v2 schemas for Phase 2 engineering investigations, patches, tests, reviews, and escalations."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class EngineeringWorkspaceDTO(BaseModel):
    id: str
    case_id: str
    workspace_path: str
    baseline_hash: str
    current_hash: str
    status: str
    git_branch: str | None = None
    fault_injection_enabled: bool
    created_at: datetime
    updated_at: datetime


class PatchAttemptDTO(BaseModel):
    id: str
    investigation_id: str
    case_id: str
    attempt_number: int
    baseline_hash: str
    proposed_diff: str
    patch_signature: str
    rationale: str
    expected_impact: str | None = None
    supporting_evidence_ids: list[str]
    affected_files: list[str]
    validation_status: str
    validation_error: str | None = None
    application_status: str
    rollback_status: str
    pre_patch_hash: str | None = None
    post_rollback_hash: str | None = None
    created_at: datetime
    updated_at: datetime


class TestExecutionDTO(BaseModel):
    id: str
    investigation_id: str
    case_id: str
    patch_attempt_id: str | None = None
    target_type: str
    command_identifier: str
    exit_code: int
    stdout: str
    stderr: str
    passed_count: int | None = None
    failed_count: int | None = None
    error_count: int | None = None
    skipped_count: int | None = None
    duration_ms: float
    timed_out: bool
    execution_environment: str
    fault_injection_active: bool
    created_at: datetime


class EngineeringReviewDTO(BaseModel):
    id: str
    investigation_id: str
    case_id: str
    patch_attempt_id: str
    approval_status: str
    approver_identity: str | None = None
    decision_notes: str | None = None
    git_branch: str | None = None
    commit_sha: str | None = None
    git_diff: str | None = None
    pr_url: str | None = None
    integration_status: str
    failure_details: str | None = None
    created_at: datetime
    updated_at: datetime


class EscalationDTO(BaseModel):
    id: str
    case_id: str
    investigation_id: str
    reason: str
    business_impact: str
    reproduction_steps: str
    evidence_ids: list[str]
    attempted_patch_ids: list[str]
    test_failure_summary: str
    remaining_uncertainties: str
    recommended_actions: str
    status: str
    created_at: datetime
    updated_at: datetime


class EngineeringInvestigationDTO(BaseModel):
    id: str
    case_id: str
    workspace_id: str | None = None
    expected_behaviour: str | None = None
    actual_behaviour: str | None = None
    reproduction_status: str
    investigation_summary: str | None = None
    root_cause_hypothesis: str | None = None
    supporting_evidence_ids: list[str]
    status: str
    patch_attempts_count: int
    created_at: datetime
    updated_at: datetime
    patch_attempts: list[PatchAttemptDTO] = Field(default_factory=list)
    test_executions: list[TestExecutionDTO] = Field(default_factory=list)
    reviews: list[EngineeringReviewDTO] = Field(default_factory=list)
    escalations: list[EscalationDTO] = Field(default_factory=list)


class ReviewDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    notes: str | None = Field(default=None, max_length=1000)
    create_pr: bool = Field(default=True)


class FaultInjectionToggleRequest(BaseModel):
    enabled: bool
