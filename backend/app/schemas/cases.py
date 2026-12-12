"""Pydantic v2 schemas for Phase 1 cases, conversations, agent runs, and knowledge."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import CaseClassification, CasePriority, CaseStatus, KnowledgeCategory
from app.schemas.engineering import EngineeringInvestigationDTO, EngineeringWorkspaceDTO
from app.schemas.product import ProductRequirementDetailDTO


# --- Request Schemas ---


class CreateCaseRequest(BaseModel):
    """Create a new case from a natural-language business or operational problem."""

    request_text: str = Field(min_length=5, max_length=8000)
    title: str | None = Field(default=None, min_length=3, max_length=255)
    run_agent: bool = Field(default=True)
    visibility: str = Field(default="team", pattern="^(team|restricted)$")


class SubmitMessageRequest(BaseModel):
    """Submit a follow-up user message to an existing case."""

    content: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = None
    run_agent: bool = Field(default=True)


class RunAgentRequest(BaseModel):
    """Execute or resume an agent run on a case."""

    conversation_id: str | None = None


# --- Response DTOs ---


class CaseSummaryDTO(BaseModel):
    id: str
    reference_code: str
    title: str
    original_request: str
    requester_identity: str
    owner_identity: str | None = None
    visibility: str = "team"
    resolution_status: str | None = None
    resolved_by_identity: str | None = None
    resolved_at: datetime | None = None
    current_classification: CaseClassification | str
    classification_subtype: str | None = None
    classification_provisional: bool
    status: CaseStatus | str
    priority: CasePriority | str
    priority_justification: str | None = None
    context_summary: str | None = None
    established_facts: list[str]
    missing_info: list[str]
    assumptions_challenged: list[str]
    human_review_reason: str | None = None
    duplicate_of_case_id: str | None = None
    version: int
    active_run_id: str | None = None
    created_at: datetime
    updated_at: datetime


class MessageDTO(BaseModel):
    id: str
    conversation_id: str
    case_id: str
    sequence_number: int
    role: str
    author_identity: str
    content: str
    metadata: dict[str, Any] | None = None
    created_at: datetime


class ConversationDTO(BaseModel):
    id: str
    case_id: str
    title: str
    channel: str
    created_by_identity: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    messages: list[MessageDTO] = Field(default_factory=list)


class ClassificationHistoryDTO(BaseModel):
    id: str
    case_id: str
    previous_classification: str
    new_classification: str
    subtype: str | None = None
    rationale: str
    supporting_evidence_ids: list[str]
    is_provisional: bool
    confidence: float | None = None
    uncertainty_notes: str | None = None
    source: str
    created_at: datetime


class EvidenceDTO(BaseModel):
    id: str
    case_id: str
    evidence_type: str
    source: str
    content: str
    provenance: str
    verification_status: str
    retrieved_at: datetime
    metadata: dict[str, Any] | None = None


class ToolExecutionDTO(BaseModel):
    id: str
    agent_run_id: str
    case_id: str
    tool_name: str
    arguments: dict[str, Any]
    result: dict[str, Any] | None = None
    success: bool
    error_message: str | None = None
    duration_ms: float
    is_mock: bool
    created_at: datetime


class AgentRunDTO(BaseModel):
    id: str
    case_id: str
    conversation_id: str
    status: str
    provider: str
    model: str
    started_at: datetime
    completed_at: datetime | None = None
    iterations: int
    tool_calls_count: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: float | None = None
    error_code: str | None = None
    error_message: str | None = None
    stop_reason: str | None = None
    tool_executions: list[ToolExecutionDTO] = Field(default_factory=list)


class ProviderErrorNotice(BaseModel):
    code: str
    message: str


class CaseDetailDTO(BaseModel):
    case: CaseSummaryDTO
    active_conversation: ConversationDTO | None = None
    classification_history: list[ClassificationHistoryDTO] = Field(default_factory=list)
    evidence: list[EvidenceDTO] = Field(default_factory=list)
    agent_runs: list[AgentRunDTO] = Field(default_factory=list)
    engineering_workspace: EngineeringWorkspaceDTO | None = None
    engineering_investigation: EngineeringInvestigationDTO | None = None
    product_requirement: ProductRequirementDetailDTO | None = None


class CaseInteractionDTO(BaseModel):
    case: CaseSummaryDTO
    conversation: ConversationDTO
    latest_run: AgentRunDTO | None = None
    assistant_message: MessageDTO | None = None
    provider_error: ProviderErrorNotice | None = None


class KnowledgeRecordDTO(BaseModel):
    id: str
    slug: str
    title: str
    category: KnowledgeCategory | str
    content: str
    source_provenance: str
    is_sample_sandbox: bool
    version: int
    status: str
    current_version_id: str | None = None
    verification_status: str = "verified"
    conflict_notes: str | None = None
    approved_by_identity: str | None = None
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class ProviderStatusDTO(BaseModel):
    provider: str
    model: str
    configured: bool
    available: bool
    checked_live: bool
    supports_tool_calling: bool
    latency_ms: float | None = None
    error_code: str | None = None
    message: str
