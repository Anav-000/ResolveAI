"""REST API endpoints for cases, conversations, messages, agent runs, and traces."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.agent.orchestrator import AgentOrchestrator
from app.agent.provider import LLMProvider, ProviderError, build_llm_provider
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import AppError, NotFoundError
from app.core.identity import ActorContext, get_trusted_actor
from app.core.logging import request_id_ctx
from app.models import AgentRun, ClassificationHistory, Conversation, Evidence, ToolExecutionRecord
from app.schemas.cases import (
    AgentRunDTO,
    CaseDetailDTO,
    CaseInteractionDTO,
    CaseSummaryDTO,
    ClassificationHistoryDTO,
    ConversationDTO,
    CreateCaseRequest,
    EvidenceDTO,
    ProviderErrorNotice,
    RunAgentRequest,
    SubmitMessageRequest,
    ToolExecutionDTO,
)
from app.schemas.common import ApiResponse, success_response
from app.services.case_service import (
    append_user_message,
    build_case_detail,
    create_case_with_initial_message,
    get_case_or_404,
    get_target_conversation,
    list_cases,
    to_agent_run_dto,
    to_case_summary_dto,
    to_classification_dto,
    to_conversation_dto,
    to_evidence_dto,
    to_message_dto,
    to_tool_execution_dto,
)
from app.tools.registry import ToolRegistry

router = APIRouter(prefix="/cases", tags=["Cases & Agent"])


def get_llm_provider(settings: Settings = Depends(get_settings)) -> LLMProvider:
    """FastAPI dependency returning the configured LLM provider (overridable in tests)."""
    return build_llm_provider(settings)


def get_current_actor(settings: Settings = Depends(get_settings)) -> ActorContext:
    """Resolve trusted server-side actor identity (never from client request body)."""
    return get_trusted_actor(settings)


def _require_permission(actor: ActorContext, permission: str) -> None:
    if permission not in actor.permissions:
        raise AppError(
            message=f"Role '{actor.role}' is not authorized for '{permission}'",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def _make_orchestrator(provider: LLMProvider, settings: Settings) -> AgentOrchestrator:
    return AgentOrchestrator(
        provider=provider,
        tool_registry=ToolRegistry(),
        settings=settings,
    )


@router.post(
    "",
    response_model=ApiResponse[CaseInteractionDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new case and optionally run initial AI intake",
)
def create_case(
    payload: CreateCaseRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: LLMProvider = Depends(get_llm_provider),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[CaseInteractionDTO]:
    _require_permission(actor, "cases:create")
    case, conv, _msg = create_case_with_initial_message(
        db,
        request_text=payload.request_text,
        title=payload.title,
        actor=actor,
        request_id=request_id_ctx.get(),
    )

    latest_run_dto: AgentRunDTO | None = None
    assistant_dto = None
    provider_error: ProviderErrorNotice | None = None

    if payload.run_agent:
        _require_permission(actor, "cases:run_agent")
        orchestrator = _make_orchestrator(provider, settings)
        try:
            outcome = orchestrator.run_turn(
                db=db,
                case=case,
                conversation_id=conv.id,
                actor=actor,
            )
            case = outcome.case
            latest_run_dto = to_agent_run_dto(db, outcome.agent_run)
            if outcome.assistant_message:
                assistant_dto = to_message_dto(outcome.assistant_message)
        except ProviderError as exc:
            # Preserve case and user message; expose clear recoverable failure details
            latest_run = (
                db.query(AgentRun)
                .filter(AgentRun.case_id == case.id)
                .order_by(AgentRun.started_at.desc())
                .first()
            )
            latest_run_dto = to_agent_run_dto(db, latest_run) if latest_run else None
            provider_error = ProviderErrorNotice(code=exc.code, message=exc.message)

    db.refresh(case)
    db.refresh(conv)
    return success_response(
        CaseInteractionDTO(
            case=to_case_summary_dto(case),
            conversation=to_conversation_dto(db, conv),
            latest_run=latest_run_dto,
            assistant_message=assistant_dto,
            provider_error=provider_error,
        )
    )


@router.get(
    "",
    response_model=ApiResponse[list[CaseSummaryDTO]],
    summary="List persisted cases with optional filtering",
)
def get_cases(
    case_status: str | None = Query(default=None, alias="status"),
    classification: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[CaseSummaryDTO]]:
    _require_permission(actor, "cases:read")
    items = list_cases(
        db,
        status=case_status,
        classification=classification,
        search=search,
    )
    return success_response(items)


@router.get(
    "/{case_id}",
    response_model=ApiResponse[CaseDetailDTO],
    summary="Retrieve full case details, history, evidence, and runs",
)
def get_case_detail(
    case_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[CaseDetailDTO]:
    _require_permission(actor, "cases:read")
    case = get_case_or_404(db, case_id)
    return success_response(build_case_detail(db, case))


@router.get(
    "/{case_id}/conversations",
    response_model=ApiResponse[list[ConversationDTO]],
    summary="Retrieve conversation threads and ordered messages for a case",
)
def get_case_conversations(
    case_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[ConversationDTO]]:
    _require_permission(actor, "cases:read")
    get_case_or_404(db, case_id)
    conversations = (
        db.query(Conversation)
        .filter(Conversation.case_id == case_id)
        .order_by(Conversation.created_at.asc())
        .all()
    )
    return success_response([to_conversation_dto(db, c) for c in conversations])


@router.post(
    "/{case_id}/messages",
    response_model=ApiResponse[CaseInteractionDTO],
    summary="Submit a follow-up message and optionally run the agent",
)
def submit_followup_message(
    case_id: str,
    payload: SubmitMessageRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: LLMProvider = Depends(get_llm_provider),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[CaseInteractionDTO]:
    _require_permission(actor, "cases:comment")
    case = get_case_or_404(db, case_id)
    conv, _msg = append_user_message(
        db,
        case=case,
        content=payload.content,
        actor=actor,
        conversation_id=payload.conversation_id,
    )

    latest_run_dto: AgentRunDTO | None = None
    assistant_dto = None
    provider_error: ProviderErrorNotice | None = None

    if payload.run_agent:
        _require_permission(actor, "cases:run_agent")
        orchestrator = _make_orchestrator(provider, settings)
        try:
            outcome = orchestrator.run_turn(
                db=db,
                case=case,
                conversation_id=conv.id,
                actor=actor,
            )
            case = outcome.case
            latest_run_dto = to_agent_run_dto(db, outcome.agent_run)
            if outcome.assistant_message:
                assistant_dto = to_message_dto(outcome.assistant_message)
        except ProviderError as exc:
            latest_run = (
                db.query(AgentRun)
                .filter(AgentRun.case_id == case.id)
                .order_by(AgentRun.started_at.desc())
                .first()
            )
            latest_run_dto = to_agent_run_dto(db, latest_run) if latest_run else None
            provider_error = ProviderErrorNotice(code=exc.code, message=exc.message)

    db.refresh(case)
    db.refresh(conv)
    return success_response(
        CaseInteractionDTO(
            case=to_case_summary_dto(case),
            conversation=to_conversation_dto(db, conv),
            latest_run=latest_run_dto,
            assistant_message=assistant_dto,
            provider_error=provider_error,
        )
    )


@router.post(
    "/{case_id}/runs",
    response_model=ApiResponse[CaseInteractionDTO],
    summary="Execute or resume an agent run on an existing case",
)
def execute_agent_run(
    case_id: str,
    payload: RunAgentRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: LLMProvider = Depends(get_llm_provider),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[CaseInteractionDTO]:
    _require_permission(actor, "cases:run_agent")
    case = get_case_or_404(db, case_id)
    conv = get_target_conversation(
        db,
        case_id=case.id,
        conversation_id=payload.conversation_id if payload else None,
    )
    orchestrator = _make_orchestrator(provider, settings)
    outcome = orchestrator.run_turn(
        db=db,
        case=case,
        conversation_id=conv.id,
        actor=actor,
    )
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


@router.get(
    "/{case_id}/classifications",
    response_model=ApiResponse[list[ClassificationHistoryDTO]],
    summary="Retrieve full classification revision history for a case",
)
def get_classification_history(
    case_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[ClassificationHistoryDTO]]:
    _require_permission(actor, "cases:read")
    get_case_or_404(db, case_id)
    rows = (
        db.query(ClassificationHistory)
        .filter(ClassificationHistory.case_id == case_id)
        .order_by(ClassificationHistory.created_at.asc())
        .all()
    )
    return success_response([to_classification_dto(r) for r in rows])


@router.get(
    "/{case_id}/evidence",
    response_model=ApiResponse[list[EvidenceDTO]],
    summary="Retrieve recorded evidence for a case",
)
def get_case_evidence(
    case_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[EvidenceDTO]]:
    _require_permission(actor, "cases:read")
    get_case_or_404(db, case_id)
    rows = (
        db.query(Evidence)
        .filter(Evidence.case_id == case_id)
        .order_by(Evidence.retrieved_at.asc())
        .all()
    )
    return success_response([to_evidence_dto(r) for r in rows])


@router.get(
    "/{case_id}/runs",
    response_model=ApiResponse[list[AgentRunDTO]],
    summary="List agent runs for a case",
)
def get_case_runs(
    case_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[AgentRunDTO]]:
    _require_permission(actor, "cases:read")
    get_case_or_404(db, case_id)
    runs = (
        db.query(AgentRun)
        .filter(AgentRun.case_id == case_id)
        .order_by(AgentRun.started_at.desc())
        .all()
    )
    return success_response([to_agent_run_dto(db, r) for r in runs])


@router.get(
    "/{case_id}/runs/{run_id}",
    response_model=ApiResponse[AgentRunDTO],
    summary="Retrieve details and tool traces for a specific agent run",
)
def get_agent_run_detail(
    case_id: str,
    run_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[AgentRunDTO]:
    _require_permission(actor, "cases:read")
    get_case_or_404(db, case_id)
    run = (
        db.query(AgentRun)
        .filter(AgentRun.case_id == case_id, AgentRun.id == run_id)
        .one_or_none()
    )
    if run is None:
        raise NotFoundError(message=f"Agent run '{run_id}' not found for case '{case_id}'")
    return success_response(to_agent_run_dto(db, run))


@router.get(
    "/{case_id}/tool-executions",
    response_model=ApiResponse[list[ToolExecutionDTO]],
    summary="Retrieve all tool execution traces for a case",
)
def get_case_tool_executions(
    case_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_current_actor),
) -> ApiResponse[list[ToolExecutionDTO]]:
    _require_permission(actor, "cases:read")
    get_case_or_404(db, case_id)
    traces = (
        db.query(ToolExecutionRecord)
        .filter(ToolExecutionRecord.case_id == case_id)
        .order_by(ToolExecutionRecord.created_at.asc())
        .all()
    )
    return success_response([to_tool_execution_dto(t) for t in traces])
