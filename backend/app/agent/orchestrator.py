"""Bounded custom tool-calling agent orchestrator with loop and failure guards."""

from dataclasses import dataclass
import json
import time

from sqlalchemy.orm import Session

from app.agent.context_builder import build_agent_context
from app.agent.provider import (
    LLMProvider,
    ProviderError,
    ProviderMessage,
    ToolCallResultPayload,
)
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.identity import ActorContext
from app.core.logging import get_logger
from app.models import AgentRun, Case, Message, ProductRequirement
from app.models.base import utc_now
from app.models.enums import AgentRunStatus, CaseStatus, MessageRole
from app.services.workflow import validate_transition
from app.tools.registry import (
    ENGINEERING_TOOL_STATUSES,
    PRODUCT_TOOL_STATUSES,
    ToolRegistry,
    ToolRuntimeContext,
)

logger = get_logger(__name__)

_COMPACT_PRESERVE_KEYS = (
    "status",
    "ok",
    "error",
    "error_code",
    "evidence_id",
    "investigation_id",
    "workspace_id",
    "patch_id",
    "attempt_number",
    "validation_status",
    "application_status",
    "rollback_status",
    "rollback_verified",
    "test_execution_id",
    "command_identifier",
    "tests_passed",
    "exit_code",
    "passed_count",
    "failed_count",
    "timed_out",
    "remaining_patch_attempts",
    "reproduction_status",
    "escalation_id",
    "review_id",
    "requirement_id",
    "requirement_version",
    "prd_version_id",
    "version_number",
    "approval_status",
    "decision_id",
    "conflict_id",
    "approval_id",
    "created_count",
    "total_tickets_for_version",
    "resolution_status",
    "git_branch",
    "commit_sha",
    "classification",
    "file_path",
    "start_line",
    "end_line",
    "total_lines",
    "entries_count",
    "count",
    "matches_count",
    "endpoint",
    "status_code",
)


def _compact_tool_result_dict(result: dict[str, object]) -> dict[str, object]:
    """Shrink stale tool output payloads from older iterations while preserving IDs and outcomes."""
    if result.get("compacted"):
        return result
    compact: dict[str, object] = {"compacted": True}
    for key in _COMPACT_PRESERVE_KEYS:
        if key in result:
            compact[key] = result[key]
    if "message" in result:
        compact["message"] = str(result["message"])[:180]
    if "stderr_excerpt" in result and result["stderr_excerpt"]:
        compact["stderr_excerpt"] = str(result["stderr_excerpt"])[:180]
    return compact


def _compact_older_tool_messages(
    conversation_messages: list[ProviderMessage],
    *,
    keep_recent_tool_turns: int = 2,
) -> None:
    """
    Replace bulky outputs in older `role="tool"` turns while keeping the latest
    `keep_recent_tool_turns` full and NEVER altering `role="model"` entries
    (`raw_provider_payload` / Gemini `thought_signature`).
    """
    tool_indices = [idx for idx, msg in enumerate(conversation_messages) if msg.role == "tool"]
    if len(tool_indices) <= keep_recent_tool_turns:
        return
    for idx in tool_indices[:-keep_recent_tool_turns]:
        msg = conversation_messages[idx]
        conversation_messages[idx] = ProviderMessage(
            role="tool",
            tool_results=[
                ToolCallResultPayload(
                    call_id=tr.call_id,
                    name=tr.name,
                    output=_compact_tool_result_dict(tr.output),
                )
                for tr in msg.tool_results
            ],
        )


class ConcurrentRunError(AppError):
    """Raised when an agent run is already active on the same case."""

    def __init__(self, case_id: str, active_run_id: str) -> None:
        super().__init__(
            message="Another agent run is already executing on this case",
            code="CONCURRENT_AGENT_RUN",
            status_code=409,
            details={"case_id": case_id, "active_run_id": active_run_id},
        )


@dataclass
class OrchestrationOutcome:
    agent_run: AgentRun
    assistant_message: Message | None
    case: Case


class AgentOrchestrator:
    """Runs bounded, persistent, tool-calling agent turns for a case."""

    def __init__(
        self,
        *,
        provider: LLMProvider,
        tool_registry: ToolRegistry,
        settings: Settings,
    ) -> None:
        self.provider = provider
        self.tool_registry = tool_registry
        self.settings = settings

    def run_turn(
        self,
        *,
        db: Session,
        case: Case,
        conversation_id: str,
        actor: ActorContext,
    ) -> OrchestrationOutcome:
        """Execute a bounded tool-calling run for the case's active conversation."""
        # Atomic concurrency guard at database level using optimistic version check
        if case.active_run_id is not None:
            raise ConcurrentRunError(case.id, case.active_run_id)

        run = AgentRun(
            case_id=case.id,
            conversation_id=conversation_id,
            status=AgentRunStatus.RUNNING.value,
            provider=self.provider.provider_name,
            model=self.provider.model_name,
            started_at=utc_now(),
        )
        db.add(run)
        db.flush()

        updated_rows = (
            db.query(Case)
            .filter(
                Case.id == case.id,
                Case.version == case.version,
                Case.active_run_id.is_(None),
            )
            .update(
                {
                    Case.active_run_id: run.id,
                    Case.version: case.version + 1,
                },
                synchronize_session=False,
            )
        )
        if updated_rows != 1:
            db.rollback()
            fresh = db.query(Case).filter(Case.id == case.id).one()
            raise ConcurrentRunError(case.id, fresh.active_run_id or "unknown")

        db.commit()
        db.refresh(case)
        db.refresh(run)

        if case.status in (CaseStatus.SUBMITTED.value, CaseStatus.AWAITING_USER.value, CaseStatus.REOPENED.value):
            has_prod_req = (
                db.query(ProductRequirement.id)
                .filter(ProductRequirement.case_id == case.id)
                .first()
                is not None
            )
            resume_status = (
                CaseStatus.PRODUCT_DISCOVERY.value
                if case.status == CaseStatus.AWAITING_USER.value
                and (
                    has_prod_req
                    or (
                        case.current_classification in ("new_feature", "enhancement")
                        and not case.classification_provisional
                    )
                )
                else CaseStatus.GATHERING_CONTEXT.value
            )
            target = validate_transition(case.status, resume_status, initiated_by_llm=True)
            case.status = target.value
            db.commit()

        built_ctx = build_agent_context(
            db, case=case, conversation_id=conversation_id, settings=self.settings
        )
        conversation_messages: list[ProviderMessage] = list(built_ctx.messages)
        is_engineering = case.status in ENGINEERING_TOOL_STATUSES
        is_product = case.status in PRODUCT_TOOL_STATUSES
        max_iterations = (
            self.settings.agent_engineering_max_iterations
            if is_engineering
            else self.settings.agent_product_max_iterations
            if is_product
            else self.settings.agent_max_iterations
        )
        max_tool_calls = (
            self.settings.agent_engineering_max_tool_calls
            if is_engineering
            else self.settings.agent_product_max_tool_calls
            if is_product
            else self.settings.agent_max_tool_calls
        )
        tool_specs = self.tool_registry.list_specs(actor, case_status=case.status)
        runtime_ctx = ToolRuntimeContext(
            db=db,
            case=case,
            conversation_id=conversation_id,
            agent_run_id=run.id,
            actor=actor,
            settings=self.settings,
        )

        run_start = time.perf_counter()
        total_prompt_tokens = 0
        total_completion_tokens = 0
        total_tokens = 0
        has_token_usage = False
        seen_tool_signatures: set[str] = set()
        duplicate_call_count = 0
        final_text: str | None = None
        stop_reason = "completed"
        run_status = AgentRunStatus.COMPLETED
        assistant_msg: Message | None = None

        try:
            iteration = 0
            while iteration < max_iterations:
                iteration += 1
                elapsed_s = time.perf_counter() - run_start
                if elapsed_s >= self.settings.agent_max_duration_seconds:
                    run_status = AgentRunStatus.TIMED_OUT
                    stop_reason = "max_execution_duration_exceeded"
                    break

                run.iterations = iteration
                tool_specs = self.tool_registry.list_specs(actor, case_status=case.status)
                if case.status in PRODUCT_TOOL_STATUSES:
                    max_iterations = max(max_iterations, self.settings.agent_product_max_iterations)
                    max_tool_calls = max(max_tool_calls, self.settings.agent_product_max_tool_calls)
                elif case.status in ENGINEERING_TOOL_STATUSES:
                    max_iterations = max(max_iterations, self.settings.agent_engineering_max_iterations)
                    max_tool_calls = max(max_tool_calls, self.settings.agent_engineering_max_tool_calls)
                response = self.provider.generate_turn(
                    system_instruction=built_ctx.system_instruction,
                    messages=conversation_messages,
                    tools=tool_specs,
                )

                if response.prompt_tokens is not None:
                    has_token_usage = True
                    total_prompt_tokens += response.prompt_tokens
                if response.completion_tokens is not None:
                    has_token_usage = True
                    total_completion_tokens += response.completion_tokens
                if response.total_tokens is not None:
                    has_token_usage = True
                    total_tokens += response.total_tokens

                if not response.tool_calls:
                    final_text = (response.text or "").strip()
                    if not final_text:
                        run_status = AgentRunStatus.FAILED
                        stop_reason = "empty_model_response"
                    else:
                        if case.status == CaseStatus.AWAITING_USER.value:
                            run_status = AgentRunStatus.AWAITING_USER
                        elif case.status == CaseStatus.AWAITING_HUMAN_REVIEW.value:
                            run_status = AgentRunStatus.AWAITING_HUMAN_REVIEW
                        else:
                            run_status = AgentRunStatus.COMPLETED
                        stop_reason = "model_final_response"
                    break

                # Record model turn with tool calls in working conversation
                conversation_messages.append(
                    ProviderMessage(
                        role="model",
                        text=response.text,
                        tool_calls=response.tool_calls,
                        raw_provider_payload=response.raw_provider_payload,
                    )
                )

                tool_results: list[ToolCallResultPayload] = []
                limit_hit = False

                for tc in response.tool_calls:
                    if run.tool_calls_count >= max_tool_calls:
                        limit_hit = True
                        tool_results.append(
                            ToolCallResultPayload(
                                call_id=tc.call_id,
                                name=tc.name,
                                output={
                                    "error": "MAX_TOOL_CALLS_REACHED",
                                    "message": "Maximum tool calls per run reached; summarize findings now.",
                                },
                            )
                        )
                        continue

                    sig = f"{tc.name}:{json.dumps(tc.arguments, sort_keys=True, default=str)}"
                    if sig in seen_tool_signatures:
                        duplicate_call_count += 1
                        tool_results.append(
                            ToolCallResultPayload(
                                call_id=tc.call_id,
                                name=tc.name,
                                output={
                                    "error": "REPEATED_IDENTICAL_TOOL_CALL",
                                    "message": (
                                        "Identical tool call with identical arguments was already executed "
                                        "in this run. Do not repeat identical calls without new evidence."
                                    ),
                                },
                            )
                        )
                        if duplicate_call_count >= 2:
                            limit_hit = True
                            stop_reason = "repeated_identical_tool_calls"
                        continue

                    run.tool_calls_count += 1
                    success, output, mutates_state = self.tool_registry.execute(
                        ctx=runtime_ctx,
                        tool_name=tc.name,
                        raw_arguments=tc.arguments,
                    )
                    if success and not mutates_state:
                        seen_tool_signatures.add(sig)
                    elif success and mutates_state:
                        # State changed, allow subsequent reads with updated context if needed
                        seen_tool_signatures.add(sig)

                    tool_results.append(
                        ToolCallResultPayload(
                            call_id=tc.call_id,
                            name=tc.name,
                            output=output,
                        )
                    )

                db.commit()
                conversation_messages.append(
                    ProviderMessage(role="tool", tool_results=tool_results)
                )
                _compact_older_tool_messages(conversation_messages, keep_recent_tool_turns=2)

                if limit_hit and stop_reason == "repeated_identical_tool_calls":
                    run_status = AgentRunStatus.MAX_ITERATIONS_REACHED
                    break
                if has_token_usage and total_tokens >= self.settings.agent_max_tokens_per_run:
                    run_status = AgentRunStatus.MAX_ITERATIONS_REACHED
                    stop_reason = "token_budget_reached"
                    final_text = (
                        f"I reached the configured per-run token budget "
                        f"({total_tokens} / {self.settings.agent_max_tokens_per_run} tokens). "
                        "All verified evidence, investigation progress, and workspace state have been saved; "
                        "you can safely resume this case to continue."
                    )
                    break
            else:
                run_status = AgentRunStatus.MAX_ITERATIONS_REACHED
                stop_reason = "max_iterations_reached"

            if not final_text and run_status in (
                AgentRunStatus.MAX_ITERATIONS_REACHED,
                AgentRunStatus.TIMED_OUT,
            ):
                final_text = (
                    "I reached the configured execution limit before completing all steps. "
                    "Any verified observations and updates so far have been saved; you can resume "
                    "this case or provide additional details."
                )

            if final_text:
                assistant_msg = _append_message(
                    db=db,
                    case_id=case.id,
                    conversation_id=conversation_id,
                    role=MessageRole.ASSISTANT.value,
                    author_identity=f"agent:{self.provider.model_name}",
                    content=final_text,
                    metadata={"agent_run_id": run.id},
                )

            run.status = run_status.value
            run.stop_reason = stop_reason
            run.completed_at = utc_now()
            run.latency_ms = round((time.perf_counter() - run_start) * 1000.0, 2)
            if has_token_usage:
                run.prompt_tokens = total_prompt_tokens
                run.completion_tokens = total_completion_tokens
                run.total_tokens = total_tokens
            case.version += 1
            db.commit()
            db.refresh(case)
            db.refresh(run)
            return OrchestrationOutcome(
                agent_run=run, assistant_message=assistant_msg, case=case
            )

        except ProviderError as exc:
            run.status = (
                AgentRunStatus.TIMED_OUT.value
                if exc.code == "PROVIDER_TIMEOUT"
                else AgentRunStatus.FAILED.value
            )
            run.error_code = exc.code
            run.error_message = exc.message
            run.stop_reason = f"provider_error:{exc.code}"
            run.completed_at = utc_now()
            run.latency_ms = round((time.perf_counter() - run_start) * 1000.0, 2)
            if has_token_usage:
                run.prompt_tokens = total_prompt_tokens
                run.completion_tokens = total_completion_tokens
                run.total_tokens = total_tokens
            db.commit()
            raise
        except Exception as exc:
            run.status = AgentRunStatus.FAILED.value
            run.error_code = "ORCHESTRATOR_ERROR"
            run.error_message = str(exc)
            run.stop_reason = "unexpected_exception"
            run.completed_at = utc_now()
            run.latency_ms = round((time.perf_counter() - run_start) * 1000.0, 2)
            db.commit()
            raise
        finally:
            db.query(Case).filter(Case.id == case.id, Case.active_run_id == run.id).update(
                {Case.active_run_id: None}, synchronize_session=False
            )
            db.commit()


def _append_message(
    *,
    db: Session,
    case_id: str,
    conversation_id: str,
    role: str,
    author_identity: str,
    content: str,
    metadata: dict[str, object] | None = None,
) -> Message:
    last_seq = (
        db.query(Message.sequence_number)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.sequence_number.desc())
        .limit(1)
        .scalar()
    )
    next_seq = (last_seq or 0) + 1
    msg = Message(
        case_id=case_id,
        conversation_id=conversation_id,
        sequence_number=next_seq,
        role=role,
        author_identity=author_identity,
        content=content,
        metadata_json=json.dumps(metadata) if metadata else None,
    )
    db.add(msg)
    db.flush()
    return msg
