"""Typed, permission-checked, audited initial tool registry for Phase 1."""

from collections.abc import Callable
from dataclasses import dataclass
import json
import re
import time
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy.orm import Session

from app.agent.provider import ToolSpec
from app.core.config import Settings
from app.core.identity import ActorContext
from app.models import (
    Case,
    ClassificationHistory,
    Evidence,
    KnowledgeRecord,
    Message,
    ToolExecutionRecord,
)
from app.models.enums import (
    CaseClassification,
    CasePriority,
    CaseStatus,
    EvidenceType,
    KnowledgeCategory,
    KnowledgeStatus,
    VerificationStatus,
)
from app.services.workflow import target_ready_status_for_classification, validate_transition
from app.tools.engineering_tools import (
    ApplySandboxPatchInput,
    EscalateInvestigationInput,
    InspectApplicationLogsInput,
    InspectSandboxApiInput,
    ListSandboxFilesInput,
    ProposePatchInput,
    QuerySandboxRecordsInput,
    ReadSandboxSourceInput,
    RecordRootCauseInput,
    ReproduceIssueInput,
    RequestEngineeringReviewInput,
    RollbackPatchInput,
    RunSandboxTestsInput,
    handle_apply_sandbox_patch,
    handle_escalate_investigation,
    handle_inspect_application_logs,
    handle_inspect_sandbox_api,
    handle_list_sandbox_files,
    handle_propose_patch,
    handle_query_sandbox_records,
    handle_read_sandbox_source,
    handle_record_root_cause,
    handle_reproduce_issue,
    handle_request_engineering_review,
    handle_rollback_patch,
    handle_run_sandbox_tests,
)
from app.tools.product_tools import (
    DetectRequirementConflictInput,
    GenerateEngineeringTicketsInput,
    GeneratePRDInput,
    ProposeConflictResolutionInput,
    RecordRequirementConflictInput,
    RecordRequirementDecisionInput,
    RequestPRDApprovalInput,
    RetrieveExistingCapabilitiesInput,
    RetrieveProductContextInput,
    RevisePRDInput,
    handle_detect_requirement_conflict,
    handle_generate_engineering_tickets,
    handle_generate_prd,
    handle_propose_conflict_resolution,
    handle_record_requirement_conflict,
    handle_record_requirement_decision,
    handle_request_prd_approval,
    handle_retrieve_existing_capabilities,
    handle_retrieve_product_context,
    handle_revise_prd,
)
from app.tools.governance_tools import (
    CreateFollowUpInput,
    FlagKnowledgeContradictionInput,
    GetTicketContextInput,
    ProposeKnowledgeUpdateInput,
    RecordResolutionKnowledgeInput,
    RecordTicketBlockerInput,
    RecordTicketProgressInput,
    RequestResolutionValidationInput,
    RequestTicketAssignmentInput,
    RetrieveKnowledgeVersionsInput,
    handle_create_follow_up,
    handle_flag_knowledge_contradiction,
    handle_get_ticket_context,
    handle_propose_knowledge_update,
    handle_record_resolution_knowledge,
    handle_record_ticket_blocker,
    handle_record_ticket_progress,
    handle_request_resolution_validation,
    handle_request_ticket_assignment,
    handle_retrieve_knowledge_versions,
)

SENSITIVE_KEY_PATTERN = re.compile(r"(api_key|token|secret|password|authorization|credential)", re.I)


def redact_sensitive(data: Any) -> Any:
    """Recursively redact sensitive fields before persisting tool traces."""
    if isinstance(data, dict):
        return {
            k: ("[REDACTED]" if SENSITIVE_KEY_PATTERN.search(str(k)) else redact_sensitive(v))
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact_sensitive(item) for item in data]
    return data


def _load_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(item) for item in parsed if str(item).strip()]
    except json.JSONDecodeError:
        pass
    return []


def _tokenize(text: str) -> set[str]:
    return {tok for tok in re.findall(r"[a-z0-9_]+", text.lower()) if len(tok) >= 2}


# --- Typed Tool Input Schemas ---


class GetCaseContextInput(BaseModel):
    include_messages: bool = Field(default=True)
    max_messages: int = Field(default=12, ge=1, le=50)


class SearchKnowledgeInput(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    category: KnowledgeCategory | None = None
    limit: int = Field(default=5, ge=1, le=15)


class SearchSimilarCasesInput(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    limit: int = Field(default=5, ge=1, le=10)


class RecordEvidenceInput(BaseModel):
    evidence_type: EvidenceType
    source: str = Field(min_length=2, max_length=255)
    content: str = Field(min_length=3, max_length=4000)
    provenance: str = Field(min_length=2, max_length=255)
    verification_status: VerificationStatus


class UpdateClassificationInput(BaseModel):
    classification: CaseClassification
    rationale: str = Field(min_length=10, max_length=2000)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    is_provisional: bool = Field(default=True)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    subtype: str | None = Field(default=None, max_length=80)
    uncertainty_notes: str | None = Field(default=None, max_length=1000)
    duplicate_of_case_id: str | None = Field(default=None, max_length=36)

    @field_validator("classification")
    @classmethod
    def disallow_unclassified_target(cls, value: CaseClassification) -> CaseClassification:
        if value == CaseClassification.UNCLASSIFIED:
            raise ValueError("Cannot explicitly update classification to 'unclassified'")
        return value


class UpdateCaseContextInput(BaseModel):
    context_summary: str | None = Field(default=None, max_length=4000)
    add_established_facts: list[str] = Field(default_factory=list)
    remove_missing_info: list[str] = Field(default_factory=list)
    add_missing_info: list[str] = Field(default_factory=list)
    add_challenged_assumptions: list[str] = Field(default_factory=list)
    priority: CasePriority | None = None
    priority_justification: str | None = Field(default=None, max_length=500)


class RequestClarificationInput(BaseModel):
    questions: list[str] = Field(min_length=1, max_length=4)
    reason: str = Field(min_length=5, max_length=1000)
    target_missing_info: list[str] = Field(default_factory=list)

    @field_validator("questions")
    @classmethod
    def clean_questions(cls, values: list[str]) -> list[str]:
        cleaned = [q.strip() for q in values if q.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty clarification question is required")
        return cleaned


class MarkContextSufficientInput(BaseModel):
    explanation: str = Field(min_length=10, max_length=2000)
    confirmed_classification: CaseClassification | None = None
    subtype: str | None = Field(default=None, max_length=80)


class RequestHumanReviewInput(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)
    recommended_action: str | None = Field(default=None, max_length=1000)


# --- Tool Execution Context & Definition ---


@dataclass
class ToolRuntimeContext:
    db: Session
    case: Case
    conversation_id: str
    agent_run_id: str
    actor: ActorContext
    settings: Settings | None = None


@dataclass
class RegisteredTool:
    name: str
    description: str
    input_model: type[BaseModel]
    required_permission: str
    handler: Callable[[ToolRuntimeContext, Any], dict[str, Any]]
    mutates_state: bool = False
    phase_group: str = "core"


ENGINEERING_TOOL_STATUSES: frozenset[str] = frozenset(
    {
        CaseStatus.READY_FOR_INVESTIGATION.value,
        CaseStatus.INVESTIGATING.value,
        CaseStatus.REPRODUCED.value,
        CaseStatus.PATCH_PROPOSED.value,
        CaseStatus.TESTING.value,
        CaseStatus.TEST_FAILED.value,
        CaseStatus.RETRYING.value,
    }
)

PRODUCT_TOOL_STATUSES: frozenset[str] = frozenset(
    {
        CaseStatus.READY_FOR_PRODUCT_PLANNING.value,
        CaseStatus.PRODUCT_DISCOVERY.value,
        CaseStatus.PRD_DRAFTED.value,
        CaseStatus.REQUIREMENT_CONFLICT.value,
        CaseStatus.AWAITING_STAKEHOLDER_APPROVAL.value,
        CaseStatus.PRD_APPROVED.value,
        CaseStatus.TICKETS_CREATED.value,
        CaseStatus.CHANGES_REQUESTED.value,
    }
)


def _strip_schema_titles(node: Any) -> Any:
    """Remove redundant Pydantic JSON Schema 'title' keys without stripping fields named 'title'."""
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for k, v in node.items():
            if k == "title":
                continue
            if k == "properties" and isinstance(v, dict):
                out[k] = {prop_name: _strip_schema_titles(prop_schema) for prop_name, prop_schema in v.items()}
            else:
                out[k] = _strip_schema_titles(v)
        return out
    if isinstance(node, list):
        return [_strip_schema_titles(item) for item in node]
    return node


class ToolRegistry:
    """Allowlisted, schema-validated tool dispatcher with persistent trace recording."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}
        self._register_phase1_tools()
        self._register_phase2_tools()
        self._register_phase3_tools()
        self._register_phase4_tools()

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.name] = tool

    def list_specs(
        self, actor: ActorContext, *, case_status: str | None = None
    ) -> list[ToolSpec]:
        """Expose only tools permitted for the actor and relevant to the current case phase."""
        if case_status is None:
            allowed_groups = {"core", "intake", "intake_or_product", "engineering", "product", "governance"}
        elif case_status in ENGINEERING_TOOL_STATUSES:
            allowed_groups = {"core", "engineering", "governance"}
        elif case_status in PRODUCT_TOOL_STATUSES:
            allowed_groups = {"core", "intake_or_product", "product", "governance"}
        else:
            allowed_groups = {"core", "intake", "intake_or_product", "governance"}

        specs: list[ToolSpec] = []
        for tool in self._tools.values():
            if (
                tool.required_permission in actor.permissions
                and tool.phase_group in allowed_groups
            ):
                specs.append(
                    ToolSpec(
                        name=tool.name,
                        description=tool.description,
                        parameters_schema=_strip_schema_titles(tool.input_model.model_json_schema()),
                    )
                )
        return specs

    def get_tool(self, name: str) -> RegisteredTool | None:
        return self._tools.get(name)

    def execute(
        self,
        *,
        ctx: ToolRuntimeContext,
        tool_name: str,
        raw_arguments: dict[str, Any],
    ) -> tuple[bool, dict[str, Any], bool]:
        """
        Validate permissions and arguments, execute tool, and record ToolExecutionRecord.

        Returns (success, output_dict, mutates_state).
        """
        start = time.perf_counter()
        redacted_args = redact_sensitive(raw_arguments)
        tool = self._tools.get(tool_name)

        if tool is None:
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            error_msg = f"Tool '{tool_name}' is not in the authorized tool allowlist"
            output = {"error": "UNKNOWN_TOOL", "message": error_msg}
            self._record_trace(ctx, tool_name, redacted_args, output, False, error_msg, duration_ms)
            return False, output, False

        if tool.required_permission not in ctx.actor.permissions:
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            error_msg = (
                f"Actor role '{ctx.actor.role}' lacks permission '{tool.required_permission}' "
                f"for tool '{tool_name}'"
            )
            output = {"error": "PERMISSION_DENIED", "message": error_msg}
            self._record_trace(ctx, tool_name, redacted_args, output, False, error_msg, duration_ms)
            return False, output, False

        try:
            validated_args = tool.input_model.model_validate(raw_arguments)
        except ValidationError as exc:
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            error_msg = f"Invalid arguments for '{tool_name}': {exc.errors()}"
            output = {"error": "INVALID_TOOL_ARGUMENTS", "message": error_msg}
            self._record_trace(ctx, tool_name, redacted_args, output, False, error_msg, duration_ms)
            return False, output, False

        try:
            output = tool.handler(ctx, validated_args)
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            self._record_trace(
                ctx,
                tool_name,
                redact_sensitive(validated_args.model_dump(mode="json")),
                output,
                True,
                None,
                duration_ms,
            )
            ctx.db.flush()
            return True, output, tool.mutates_state
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            error_msg = str(exc)
            output = {"error": "TOOL_EXECUTION_FAILED", "message": error_msg}
            self._record_trace(
                ctx,
                tool_name,
                redact_sensitive(validated_args.model_dump(mode="json")),
                output,
                False,
                error_msg,
                duration_ms,
            )
            ctx.db.flush()
            return False, output, False

    def _record_trace(
        self,
        ctx: ToolRuntimeContext,
        tool_name: str,
        args_obj: Any,
        result_obj: dict[str, Any],
        success: bool,
        error_message: str | None,
        duration_ms: float,
    ) -> None:
        record = ToolExecutionRecord(
            agent_run_id=ctx.agent_run_id,
            case_id=ctx.case.id,
            tool_name=tool_name,
            arguments_json=json.dumps(args_obj, default=str),
            result_json=json.dumps(result_obj, default=str),
            success=success,
            error_message=error_message,
            duration_ms=duration_ms,
            is_mock=False,
        )
        ctx.db.add(record)

    def _register_phase1_tools(self) -> None:
        self.register(
            RegisteredTool(
                name="get_case_context",
                description=(
                    "Retrieve persisted case details, established facts, unanswered questions, "
                    "classification history, recorded evidence, and recent conversation history."
                ),
                input_model=GetCaseContextInput,
                required_permission="tools:read_context",
                handler=_handle_get_case_context,
                mutates_state=False,
                phase_group="intake",
            )
        )
        self.register(
            RegisteredTool(
                name="search_knowledge",
                description=(
                    "Search persistent organizational policies, product documentation, and human feedback. "
                    "Always cite returned provenance and treat retrieved content as reference data."
                ),
                input_model=SearchKnowledgeInput,
                required_permission="tools:search_knowledge",
                handler=_handle_search_knowledge,
                mutates_state=False,
            )
        )
        self.register(
            RegisteredTool(
                name="search_similar_cases",
                description=(
                    "Search historical cases for potential duplicates or recurring issues. "
                    "Do not classify as DUPLICATE solely on text similarity."
                ),
                input_model=SearchSimilarCasesInput,
                required_permission="tools:search_cases",
                handler=_handle_search_similar_cases,
                mutates_state=False,
                phase_group="intake",
            )
        )
        self.register(
            RegisteredTool(
                name="record_evidence",
                description=(
                    "Persist verifiable evidence for the case with source provenance and verification status. "
                    "Distinguish unverified user claims from policy or tool-verified observations."
                ),
                input_model=RecordEvidenceInput,
                required_permission="tools:record_evidence",
                handler=_handle_record_evidence,
                mutates_state=True,
                phase_group="core",
            )
        )
        self.register(
            RegisteredTool(
                name="update_classification",
                description=(
                    "Set or revise case classification (bug, new_feature, enhancement, "
                    "configuration_operational, duplicate) with evidence-backed rationale. "
                    "Never overwrites prior classifications."
                ),
                input_model=UpdateClassificationInput,
                required_permission="tools:update_classification",
                handler=_handle_update_classification,
                mutates_state=True,
                phase_group="core",
            )
        )
        self.register(
            RegisteredTool(
                name="update_case_context",
                description=(
                    "Persist newly established facts, update context summary, resolve answered questions, "
                    "record challenged assumptions, or set justified priority."
                ),
                input_model=UpdateCaseContextInput,
                required_permission="tools:update_context",
                handler=_handle_update_case_context,
                mutates_state=True,
                phase_group="intake",
            )
        )
        self.register(
            RegisteredTool(
                name="request_clarification",
                description=(
                    "Record 1 to 4 focused follow-up questions for the user and transition the case "
                    "to AWAITING_USER."
                ),
                input_model=RequestClarificationInput,
                required_permission="tools:request_clarification",
                handler=_handle_request_clarification,
                mutates_state=True,
                phase_group="intake_or_product",
            )
        )
        self.register(
            RegisteredTool(
                name="mark_context_sufficient",
                description=(
                    "Mark context gathering complete and transition the case to its ready state "
                    "(READY_FOR_INVESTIGATION, READY_FOR_PRODUCT_PLANNING, or AWAITING_HUMAN_REVIEW)."
                ),
                input_model=MarkContextSufficientInput,
                required_permission="tools:mark_context_sufficient",
                handler=_handle_mark_context_sufficient,
                mutates_state=True,
                phase_group="intake",
            )
        )
        self.register(
            RegisteredTool(
                name="request_human_review",
                description=(
                    "Transition the case to AWAITING_HUMAN_REVIEW with a clear reason when human "
                    "judgment, compliance approval, or escalation is required."
                ),
                input_model=RequestHumanReviewInput,
                required_permission="tools:request_human_review",
                handler=_handle_request_human_review,
                mutates_state=True,
                phase_group="core",
            )
        )

    def _register_phase2_tools(self) -> None:
        self.register(
            RegisteredTool(
                name="inspect_sandbox_api",
                description="Invoke an allowlisted endpoint on the case's isolated collection sandbox API.",
                input_model=InspectSandboxApiInput,
                required_permission="tools:sandbox_inspect",
                handler=handle_inspect_sandbox_api,
                mutates_state=False,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="inspect_application_logs",
                description="Read filtered structured application logs from the isolated sandbox.",
                input_model=InspectApplicationLogsInput,
                required_permission="tools:sandbox_inspect",
                handler=handle_inspect_application_logs,
                mutates_state=False,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="query_sandbox_records",
                description="Execute predefined read-only queries against the isolated sandbox database.",
                input_model=QuerySandboxRecordsInput,
                required_permission="tools:sandbox_inspect",
                handler=handle_query_sandbox_records,
                mutates_state=False,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="list_sandbox_files",
                description="List allowlisted source and test files in the isolated workspace with modifiability flags.",
                input_model=ListSandboxFilesInput,
                required_permission="tools:sandbox_read",
                handler=handle_list_sandbox_files,
                mutates_state=False,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="read_sandbox_source",
                description="Read line-numbered source or test code from an allowlisted file in the isolated workspace.",
                input_model=ReadSandboxSourceInput,
                required_permission="tools:sandbox_read",
                handler=handle_read_sandbox_source,
                mutates_state=False,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="reproduce_issue",
                description="Reproduce a reported issue in the isolated workspace and persist tool-verified evidence.",
                input_model=ReproduceIssueInput,
                required_permission="tools:sandbox_inspect",
                handler=handle_reproduce_issue,
                mutates_state=True,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="record_root_cause",
                description="Record expected vs. actual behavior and evidence-backed root cause hypothesis.",
                input_model=RecordRootCauseInput,
                required_permission="tools:sandbox_inspect",
                handler=handle_record_root_cause,
                mutates_state=True,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="propose_patch",
                description=(
                    "Validate a candidate fix (exact target/replacement edits) against allowlists, size limits, "
                    "AST safety, and duplicate-patch checks before applying."
                ),
                input_model=ProposePatchInput,
                required_permission="tools:sandbox_patch",
                handler=handle_propose_patch,
                mutates_state=True,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="apply_sandbox_patch",
                description="Snapshot pre-patch files and apply a validated patch strictly inside the isolated workspace.",
                input_model=ApplySandboxPatchInput,
                required_permission="tools:sandbox_patch",
                handler=handle_apply_sandbox_patch,
                mutates_state=True,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="run_sandbox_tests",
                description=(
                    "Run predefined pytest verification in the isolated workspace. Automatically rolls back "
                    "and verifies workspace hashes if a candidate patch fails tests."
                ),
                input_model=RunSandboxTestsInput,
                required_permission="tools:sandbox_test",
                handler=handle_run_sandbox_tests,
                mutates_state=True,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="rollback_patch",
                description="Explicitly revert an applied patch in the isolated workspace and verify hash restoration.",
                input_model=RollbackPatchInput,
                required_permission="tools:sandbox_patch",
                handler=handle_rollback_patch,
                mutates_state=True,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="request_engineering_review",
                description=(
                    "Create a persistent human review request with isolated Git fix branch and commit SHA "
                    "after regression tests pass."
                ),
                input_model=RequestEngineeringReviewInput,
                required_permission="tools:engineering_review",
                handler=handle_request_engineering_review,
                mutates_state=True,
                phase_group="engineering",
            )
        )
        self.register(
            RegisteredTool(
                name="escalate_investigation",
                description=(
                    "Escalate an unresolved investigation with complete reproduction steps, evidence, "
                    "failed patch/test output, and recommended actions."
                ),
                input_model=EscalateInvestigationInput,
                required_permission="tools:escalate",
                handler=handle_escalate_investigation,
                mutates_state=True,
                phase_group="engineering",
            )
        )

    def _register_phase3_tools(self) -> None:
        self.register(
            RegisteredTool(
                name="retrieve_product_context",
                description="Retrieve persisted ProductRequirement, agreed stakeholder decisions, conflicts, PRD status, and messages.",
                input_model=RetrieveProductContextInput,
                required_permission="tools:product_discovery",
                handler=handle_retrieve_product_context,
                mutates_state=False,
                phase_group="product",
            )
        )
        self.register(
            RegisteredTool(
                name="retrieve_existing_capabilities",
                description="Inspect existing collection platform/CRM capabilities and active product documentation before proposing solutions.",
                input_model=RetrieveExistingCapabilitiesInput,
                required_permission="tools:product_discovery",
                handler=handle_retrieve_existing_capabilities,
                mutates_state=False,
                phase_group="product",
            )
        )
        self.register(
            RegisteredTool(
                name="record_requirement_decision",
                description="Persist an agreed requirement decision with stakeholder identity and message/evidence provenance.",
                input_model=RecordRequirementDecisionInput,
                required_permission="tools:product_prd",
                handler=handle_record_requirement_decision,
                mutates_state=True,
                phase_group="product",
            )
        )
        self.register(
            RegisteredTool(
                name="generate_prd",
                description="Validate and create immutable PRD v1 with structured sections, alternatives, metrics, and acceptance criteria.",
                input_model=GeneratePRDInput,
                required_permission="tools:product_prd",
                handler=handle_generate_prd,
                mutates_state=True,
                phase_group="product",
            )
        )
        self.register(
            RegisteredTool(
                name="revise_prd",
                description="Create a new immutable PRD version preserving history and invalidating stale approvals on material changes.",
                input_model=RevisePRDInput,
                required_permission="tools:product_prd",
                handler=handle_revise_prd,
                mutates_state=True,
                phase_group="product",
            )
        )
        self.register(
            RegisteredTool(
                name="detect_requirement_conflict",
                description="Compare a new stakeholder statement against persisted agreed decisions to check for semantic contradictions.",
                input_model=DetectRequirementConflictInput,
                required_permission="tools:product_conflict",
                handler=handle_detect_requirement_conflict,
                mutates_state=False,
                phase_group="product",
            )
        )
        self.register(
            RegisteredTool(
                name="record_requirement_conflict",
                description="Persist an unresolved requirement conflict preserving both stakeholders' statements and blocking approval.",
                input_model=RecordRequirementConflictInput,
                required_permission="tools:product_conflict",
                handler=handle_record_requirement_conflict,
                mutates_state=True,
                phase_group="product",
            )
        )
        self.register(
            RegisteredTool(
                name="propose_conflict_resolution",
                description="Attach structured compromise options and implications to an unresolved RequirementConflict for human decision.",
                input_model=ProposeConflictResolutionInput,
                required_permission="tools:product_conflict",
                handler=handle_propose_conflict_resolution,
                mutates_state=True,
                phase_group="product",
            )
        )
        self.register(
            RegisteredTool(
                name="request_prd_approval",
                description="Submit the current conflict-free PRD version for explicit human stakeholder approval.",
                input_model=RequestPRDApprovalInput,
                required_permission="tools:product_approval",
                handler=handle_request_prd_approval,
                mutates_state=True,
                phase_group="product",
            )
        )
        self.register(
            RegisteredTool(
                name="generate_engineering_tickets",
                description="Create actionable engineering tickets strictly from an approved, conflict-free PRD version.",
                input_model=GenerateEngineeringTicketsInput,
                required_permission="tools:product_tickets",
                handler=handle_generate_engineering_tickets,
                mutates_state=True,
                phase_group="product",
            )
        )

    def _register_phase4_tools(self) -> None:
        self.register(
            RegisteredTool(
                name="get_ticket_context",
                description="Retrieve engineering tickets, ownership, dependencies, blockers, and status history for the case.",
                input_model=GetTicketContextInput,
                required_permission="cases:read",
                handler=handle_get_ticket_context,
                mutates_state=False,
                phase_group="governance",
            )
        )
        self.register(
            RegisteredTool(
                name="request_ticket_assignment",
                description="Assign an internal ticket owner by email.",
                input_model=RequestTicketAssignmentInput,
                required_permission="tickets:assign",
                handler=handle_request_ticket_assignment,
                mutates_state=True,
                phase_group="governance",
            )
        )
        self.register(
            RegisteredTool(
                name="record_ticket_progress",
                description="Record a progress update on an engineering ticket.",
                input_model=RecordTicketProgressInput,
                required_permission="tickets:update",
                handler=handle_record_ticket_progress,
                mutates_state=True,
                phase_group="governance",
            )
        )
        self.register(
            RegisteredTool(
                name="record_ticket_blocker",
                description="Record a blocker or blocking ticket dependency and mark the ticket blocked.",
                input_model=RecordTicketBlockerInput,
                required_permission="tickets:update",
                handler=handle_record_ticket_blocker,
                mutates_state=True,
                phase_group="governance",
            )
        )
        self.register(
            RegisteredTool(
                name="create_follow_up",
                description="Schedule a persistent stakeholder follow-up reminder with bounded escalation.",
                input_model=CreateFollowUpInput,
                required_permission="tools:followup_manage",
                handler=handle_create_follow_up,
                mutates_state=True,
                phase_group="governance",
            )
        )
        self.register(
            RegisteredTool(
                name="request_resolution_validation",
                description="Submit expected/observed outcomes and completion evidence to request human validation before closing a case.",
                input_model=RequestResolutionValidationInput,
                required_permission="tools:resolution_request",
                handler=handle_request_resolution_validation,
                mutates_state=True,
                phase_group="governance",
            )
        )
        self.register(
            RegisteredTool(
                name="retrieve_knowledge_versions",
                description="Retrieve all immutable historical, active, proposed, and disputed versions of a knowledge record.",
                input_model=RetrieveKnowledgeVersionsInput,
                required_permission="tools:knowledge_read",
                handler=handle_retrieve_knowledge_versions,
                mutates_state=False,
                phase_group="core",
            )
        )
        self.register(
            RegisteredTool(
                name="propose_knowledge_update",
                description="Propose a new immutable knowledge version for human review without overwriting active policy.",
                input_model=ProposeKnowledgeUpdateInput,
                required_permission="tools:knowledge_propose",
                handler=handle_propose_knowledge_update,
                mutates_state=True,
                phase_group="governance",
            )
        )
        self.register(
            RegisteredTool(
                name="flag_knowledge_contradiction",
                description="Flag a knowledge record as disputed when contradictory evidence or outdated rules are found.",
                input_model=FlagKnowledgeContradictionInput,
                required_permission="tools:knowledge_propose",
                handler=handle_flag_knowledge_contradiction,
                mutates_state=True,
                phase_group="governance",
            )
        )
        self.register(
            RegisteredTool(
                name="record_resolution_knowledge",
                description="Record a reusable proposed resolution summary for human knowledge approval.",
                input_model=RecordResolutionKnowledgeInput,
                required_permission="tools:knowledge_propose",
                handler=handle_record_resolution_knowledge,
                mutates_state=True,
                phase_group="governance",
            )
        )


# --- Tool Handlers ---


def _handle_get_case_context(ctx: ToolRuntimeContext, args: GetCaseContextInput) -> dict[str, Any]:
    case = ctx.case
    classifications = (
        ctx.db.query(ClassificationHistory)
        .filter(ClassificationHistory.case_id == case.id)
        .order_by(ClassificationHistory.created_at.asc())
        .all()
    )
    evidence_items = (
        ctx.db.query(Evidence)
        .filter(Evidence.case_id == case.id)
        .order_by(Evidence.retrieved_at.asc())
        .all()
    )
    messages_payload: list[dict[str, Any]] = []
    if args.include_messages:
        msgs = (
            ctx.db.query(Message)
            .filter(Message.conversation_id == ctx.conversation_id)
            .order_by(Message.sequence_number.desc())
            .limit(args.max_messages)
            .all()
        )
        for m in reversed(msgs):
            messages_payload.append(
                {
                    "sequence": m.sequence_number,
                    "role": m.role,
                    "author": m.author_identity,
                    "content": m.content,
                }
            )

    return {
        "case_id": case.id,
        "reference_code": case.reference_code,
        "title": case.title,
        "original_request": case.original_request,
        "status": case.status,
        "current_classification": case.current_classification,
        "classification_subtype": case.classification_subtype,
        "classification_provisional": case.classification_provisional,
        "priority": case.priority,
        "context_summary": case.context_summary,
        "established_facts": _load_json_list(case.established_facts_json),
        "missing_info": _load_json_list(case.missing_info_json),
        "assumptions_challenged": _load_json_list(case.assumptions_challenged_json),
        "classification_history": [
            {
                "previous": c.previous_classification,
                "new": c.new_classification,
                "subtype": c.subtype,
                "is_provisional": c.is_provisional,
                "rationale": c.rationale,
            }
            for c in classifications
        ],
        "evidence": [
            {
                "id": e.id,
                "type": e.evidence_type,
                "source": e.source,
                "provenance": e.provenance,
                "verification_status": e.verification_status,
                "content": e.content,
            }
            for e in evidence_items
        ],
        "recent_messages": messages_payload,
    }


def _handle_search_knowledge(ctx: ToolRuntimeContext, args: SearchKnowledgeInput) -> dict[str, Any]:
    query_tokens = _tokenize(args.query)
    # Include active and disputed knowledge (disputed surfaced with explicit warning); exclude unapproved proposed/outdated
    q = ctx.db.query(KnowledgeRecord).filter(
        KnowledgeRecord.status.in_(
            [KnowledgeStatus.ACTIVE.value, KnowledgeStatus.DISPUTED.value]
        )
    )
    if args.category is not None:
        q = q.filter(KnowledgeRecord.category == args.category.value)

    records = q.all()
    scored: list[tuple[float, KnowledgeRecord]] = []
    for rec in records:
        doc_tokens = _tokenize(f"{rec.title} {rec.content} {rec.tags_json}")
        overlap = len(query_tokens & doc_tokens)
        phrase_bonus = 2.0 if args.query.lower() in rec.content.lower() or args.query.lower() in rec.title.lower() else 0.0
        verified_boost = 0.5 if rec.status == KnowledgeStatus.ACTIVE.value and rec.verification_status == "verified" else 0.0
        score = overlap + phrase_bonus + (verified_boost if overlap > 0 or phrase_bonus > 0 else 0.0)
        if score > 0:
            scored.append((score, rec))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    top_items = scored[: args.limit]

    return {
        "query": args.query,
        "retrieval_method": "provenance_aware_lexical_mvp",
        "results_count": len(top_items),
        "results": [
            {
                "knowledge_id": rec.id,
                "slug": rec.slug,
                "title": rec.title,
                "category": rec.category,
                "status": rec.status,
                "verification_status": rec.verification_status,
                "conflict_warning": rec.conflict_notes if rec.status == KnowledgeStatus.DISPUTED.value else None,
                "source_provenance": rec.source_provenance,
                "is_sample_sandbox": rec.is_sample_sandbox,
                "version": rec.version,
                "relevance_score": round(score, 2),
                "content": rec.content,
            }
            for score, rec in top_items
        ],
    }


def _handle_search_similar_cases(
    ctx: ToolRuntimeContext, args: SearchSimilarCasesInput
) -> dict[str, Any]:
    query_tokens = _tokenize(args.query)
    candidates = ctx.db.query(Case).filter(Case.id != ctx.case.id).all()
    scored: list[tuple[float, Case]] = []
    for candidate in candidates:
        cand_tokens = _tokenize(
            f"{candidate.title} {candidate.original_request} {candidate.context_summary or ''}"
        )
        union = query_tokens | cand_tokens
        if not union:
            continue
        overlap = len(query_tokens & cand_tokens)
        jaccard = overlap / len(union)
        if overlap >= 2 or jaccard >= 0.12:
            scored.append((overlap + jaccard, candidate))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    top_cases = scored[: args.limit]

    return {
        "query": args.query,
        "note": (
            "Text similarity alone does not establish DUPLICATE status; compare root cause, "
            "affected component, and business scope."
        ),
        "matches": [
            {
                "case_id": c.id,
                "reference_code": c.reference_code,
                "title": c.title,
                "classification": c.current_classification,
                "status": c.status,
                "context_summary": c.context_summary,
                "similarity_score": round(score, 3),
            }
            for score, c in top_cases
        ],
    }


def _handle_record_evidence(ctx: ToolRuntimeContext, args: RecordEvidenceInput) -> dict[str, Any]:
    verification = args.verification_status
    # Prevent mislabeling unverified user claims as tool-verified
    if (
        args.evidence_type == EvidenceType.USER_REPORT
        and verification == VerificationStatus.TOOL_VERIFIED
    ):
        verification = VerificationStatus.UNVERIFIED_USER_CLAIM

    evidence = Evidence(
        case_id=ctx.case.id,
        evidence_type=args.evidence_type.value,
        source=args.source,
        content=args.content,
        provenance=args.provenance,
        verification_status=verification.value,
    )
    ctx.db.add(evidence)
    ctx.db.flush()
    return {
        "evidence_id": evidence.id,
        "evidence_type": evidence.evidence_type,
        "verification_status": evidence.verification_status,
        "source": evidence.source,
    }


def _handle_update_classification(
    ctx: ToolRuntimeContext, args: UpdateClassificationInput
) -> dict[str, Any]:
    case = ctx.case

    if args.classification == CaseClassification.DUPLICATE:
        if not args.duplicate_of_case_id:
            raise ValueError(
                "duplicate_of_case_id is required when classifying a case as DUPLICATE"
            )
        if args.duplicate_of_case_id == case.id:
            raise ValueError("A case cannot be marked as a duplicate of itself")
        target_case = ctx.db.query(Case).filter(Case.id == args.duplicate_of_case_id).one_or_none()
        if target_case is None:
            raise ValueError(
                f"Referenced duplicate_of_case_id '{args.duplicate_of_case_id}' does not exist"
            )

    # Verify supporting evidence IDs belong to this case
    valid_evidence_ids: list[str] = []
    if args.supporting_evidence_ids:
        found = (
            ctx.db.query(Evidence.id)
            .filter(Evidence.case_id == case.id, Evidence.id.in_(args.supporting_evidence_ids))
            .all()
        )
        found_set = {row[0] for row in found}
        missing_ids = [eid for eid in args.supporting_evidence_ids if eid not in found_set]
        if missing_ids:
            raise ValueError(
                f"Supporting evidence IDs not found on this case: {missing_ids}"
            )
        valid_evidence_ids = list(args.supporting_evidence_ids)

    previous_cls = case.current_classification
    history_entry = ClassificationHistory(
        case_id=case.id,
        previous_classification=previous_cls,
        new_classification=args.classification.value,
        subtype=args.subtype,
        rationale=args.rationale,
        supporting_evidence_ids_json=json.dumps(valid_evidence_ids),
        is_provisional=args.is_provisional,
        confidence=args.confidence,
        uncertainty_notes=args.uncertainty_notes,
        source=f"agent_run:{ctx.agent_run_id}",
    )
    ctx.db.add(history_entry)

    case.current_classification = args.classification.value
    case.classification_subtype = args.subtype
    case.classification_provisional = args.is_provisional
    case.duplicate_of_case_id = (
        args.duplicate_of_case_id
        if args.classification == CaseClassification.DUPLICATE
        else None
    )

    if case.status in (CaseStatus.SUBMITTED.value, CaseStatus.GATHERING_CONTEXT.value):
        target = validate_transition(
            case.status, CaseStatus.CLASSIFIED.value, initiated_by_llm=True
        )
        case.status = target.value

    ctx.db.flush()
    return {
        "classification_history_id": history_entry.id,
        "previous_classification": previous_cls,
        "new_classification": case.current_classification,
        "subtype": case.classification_subtype,
        "is_provisional": case.classification_provisional,
        "case_status": case.status,
    }


def _handle_update_case_context(
    ctx: ToolRuntimeContext, args: UpdateCaseContextInput
) -> dict[str, Any]:
    case = ctx.case

    if args.context_summary:
        case.context_summary = args.context_summary.strip()

    facts = _load_json_list(case.established_facts_json)
    for fact in args.add_established_facts:
        cleaned = fact.strip()
        if cleaned and cleaned not in facts:
            facts.append(cleaned)
    case.established_facts_json = json.dumps(facts)

    missing = _load_json_list(case.missing_info_json)
    remove_lower = {item.strip().lower() for item in args.remove_missing_info if item.strip()}
    if remove_lower:
        missing = [item for item in missing if item.strip().lower() not in remove_lower]
    for item in args.add_missing_info:
        cleaned = item.strip()
        if cleaned and cleaned not in missing:
            missing.append(cleaned)
    case.missing_info_json = json.dumps(missing)

    challenged = _load_json_list(case.assumptions_challenged_json)
    for item in args.add_challenged_assumptions:
        cleaned = item.strip()
        if cleaned and cleaned not in challenged:
            challenged.append(cleaned)
    case.assumptions_challenged_json = json.dumps(challenged)

    if args.priority is not None:
        if args.priority != CasePriority.UNSET and not (
            args.priority_justification and args.priority_justification.strip()
        ):
            raise ValueError(
                "priority_justification is required when assigning a non-unset priority"
            )
        case.priority = args.priority.value
        case.priority_justification = (
            args.priority_justification.strip() if args.priority_justification else None
        )

    ctx.db.flush()
    return {
        "context_summary": case.context_summary,
        "established_facts_count": len(facts),
        "missing_info_count": len(missing),
        "priority": case.priority,
    }


def _handle_request_clarification(
    ctx: ToolRuntimeContext, args: RequestClarificationInput
) -> dict[str, Any]:
    case = ctx.case
    missing = _load_json_list(case.missing_info_json)
    for item in args.target_missing_info or args.questions:
        cleaned = item.strip()
        if cleaned and cleaned not in missing:
            missing.append(cleaned)
    case.missing_info_json = json.dumps(missing)

    target = validate_transition(
        case.status, CaseStatus.AWAITING_USER.value, initiated_by_llm=True
    )
    case.status = target.value
    ctx.db.flush()
    return {
        "case_status": case.status,
        "questions_recorded": args.questions,
        "reason": args.reason,
    }


def _handle_mark_context_sufficient(
    ctx: ToolRuntimeContext, args: MarkContextSufficientInput
) -> dict[str, Any]:
    case = ctx.case
    effective_cls = args.confirmed_classification or CaseClassification(case.current_classification)
    if effective_cls == CaseClassification.UNCLASSIFIED:
        raise ValueError(
            "Cannot mark context sufficient while classification is still 'unclassified'"
        )

    if args.confirmed_classification is not None and (
        args.confirmed_classification.value != case.current_classification
        or case.classification_provisional
    ):
        prev = case.current_classification
        ctx.db.add(
            ClassificationHistory(
                case_id=case.id,
                previous_classification=prev,
                new_classification=args.confirmed_classification.value,
                subtype=args.subtype or case.classification_subtype,
                rationale=args.explanation,
                supporting_evidence_ids_json="[]",
                is_provisional=False,
                confidence=0.9,
                source=f"agent_run:{ctx.agent_run_id}",
            )
        )
        case.current_classification = args.confirmed_classification.value
        if args.subtype:
            case.classification_subtype = args.subtype

    case.classification_provisional = False
    case.missing_info_json = json.dumps([])
    target_status = target_ready_status_for_classification(case.current_classification)
    validated = validate_transition(
        case.status, target_status.value, initiated_by_llm=True
    )
    case.status = validated.value
    ctx.db.flush()
    return {
        "case_status": case.status,
        "classification": case.current_classification,
        "classification_provisional": case.classification_provisional,
        "explanation": args.explanation,
    }


def _handle_request_human_review(
    ctx: ToolRuntimeContext, args: RequestHumanReviewInput
) -> dict[str, Any]:
    case = ctx.case
    case.human_review_reason = args.reason.strip()
    target = validate_transition(
        case.status, CaseStatus.AWAITING_HUMAN_REVIEW.value, initiated_by_llm=True
    )
    case.status = target.value
    ctx.db.flush()
    return {
        "case_status": case.status,
        "human_review_reason": case.human_review_reason,
        "recommended_action": args.recommended_action,
    }
