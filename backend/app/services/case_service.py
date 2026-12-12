"""Domain services for cases, conversations, evidence, tool traces, and knowledge."""

import json
import re
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.identity import ActorContext
from app.models import (
    AgentRun,
    AuditEvent,
    Case,
    ClassificationHistory,
    Conversation,
    EngineeringInvestigation,
    EngineeringReview,
    EngineeringWorkspace,
    EscalationRecord,
    Evidence,
    KnowledgeRecord,
    Message,
    PatchAttempt,
    TestExecution,
    ToolExecutionRecord,
)
from app.models.enums import (
    CaseClassification,
    CaseStatus,
    EvidenceType,
    KnowledgeStatus,
    MessageRole,
    VerificationStatus,
)
from app.schemas.cases import (
    AgentRunDTO,
    CaseDetailDTO,
    CaseSummaryDTO,
    ClassificationHistoryDTO,
    ConversationDTO,
    EvidenceDTO,
    KnowledgeRecordDTO,
    MessageDTO,
    ToolExecutionDTO,
)
from app.schemas.engineering import (
    EngineeringInvestigationDTO,
    EngineeringReviewDTO,
    EngineeringWorkspaceDTO,
    EscalationDTO,
    PatchAttemptDTO,
    TestExecutionDTO as EngineeringTestExecutionDTO,
)
from app.services.product_service import to_product_requirement_detail_dto


def _safe_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    except json.JSONDecodeError:
        pass
    return []


def _safe_json_dict(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return None


def _derive_title(request_text: str) -> str:
    cleaned = re.sub(r"\s+", " ", request_text.strip())
    if len(cleaned) <= 80:
        return cleaned
    return cleaned[:77].rstrip() + "..."


def _next_reference_code(db: Session) -> str:
    refs = db.query(Case.reference_code).all()
    max_num = 0
    for (ref,) in refs:
        match = re.match(r"^RAI-(\d+)$", ref or "")
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"RAI-{max_num + 1:04d}"


def create_case_with_initial_message(
    db: Session,
    *,
    request_text: str,
    title: str | None,
    actor: ActorContext,
    visibility: str = "team",
    request_id: str | None = None,
) -> tuple[Case, Conversation, Message]:
    """Persist a new Case, initial Conversation, initial user Message, and USER_REPORT Evidence."""
    ref_code = _next_reference_code(db)
    case = Case(
        reference_code=ref_code,
        title=(title.strip() if title else _derive_title(request_text)),
        original_request=request_text.strip(),
        requester_identity=actor.identity,
        owner_identity=actor.identity,
        visibility=visibility if visibility in ("team", "restricted") else "team",
        current_classification=CaseClassification.UNCLASSIFIED.value,
        classification_provisional=True,
        status=CaseStatus.SUBMITTED.value,
    )
    db.add(case)
    db.flush()

    conv = Conversation(
        case_id=case.id,
        title=f"Intake Conversation ({ref_code})",
        channel="web",
        created_by_identity=actor.identity,
        is_active=True,
    )
    db.add(conv)
    db.flush()

    msg = Message(
        conversation_id=conv.id,
        case_id=case.id,
        sequence_number=1,
        role=MessageRole.USER.value,
        author_identity=actor.identity,
        content=request_text.strip(),
    )
    db.add(msg)
    db.flush()

    db.add(
        Evidence(
            case_id=case.id,
            evidence_type=EvidenceType.USER_REPORT.value,
            source=f"user_message:{msg.id}",
            content=request_text.strip(),
            provenance="user_reported",
            verification_status=VerificationStatus.UNVERIFIED_USER_CLAIM.value,
        )
    )
    db.add(
        AuditEvent(
            action="case.created",
            entity_type="case",
            entity_id=case.id,
            details_json=json.dumps({"reference_code": ref_code, "actor": actor.identity}),
            request_id=request_id,
        )
    )
    db.commit()
    db.refresh(case)
    db.refresh(conv)
    db.refresh(msg)
    return case, conv, msg


def append_user_message(
    db: Session,
    *,
    case: Case,
    content: str,
    actor: ActorContext,
    conversation_id: str | None = None,
) -> tuple[Conversation, Message]:
    """Persist a follow-up user message to an existing case conversation."""
    conv = get_target_conversation(db, case_id=case.id, conversation_id=conversation_id)
    last_seq = (
        db.query(Message.sequence_number)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.sequence_number.desc())
        .limit(1)
        .scalar()
    )
    msg = Message(
        conversation_id=conv.id,
        case_id=case.id,
        sequence_number=(last_seq or 0) + 1,
        role=MessageRole.USER.value,
        author_identity=actor.identity,
        content=content.strip(),
    )
    db.add(msg)
    db.flush()
    db.add(
        Evidence(
            case_id=case.id,
            evidence_type=EvidenceType.USER_REPORT.value,
            source=f"user_message:{msg.id}",
            content=content.strip(),
            provenance="user_reported",
            verification_status=VerificationStatus.UNVERIFIED_USER_CLAIM.value,
        )
    )
    db.commit()
    db.refresh(conv)
    db.refresh(msg)
    return conv, msg


def get_case_or_404(db: Session, case_id: str) -> Case:
    case = db.query(Case).filter(Case.id == case_id).one_or_none()
    if case is None:
        raise NotFoundError(message=f"Case '{case_id}' not found")
    return case


def get_target_conversation(
    db: Session, *, case_id: str, conversation_id: str | None = None
) -> Conversation:
    q = db.query(Conversation).filter(Conversation.case_id == case_id)
    if conversation_id:
        conv = q.filter(Conversation.id == conversation_id).one_or_none()
        if conv is None:
            raise NotFoundError(
                message=f"Conversation '{conversation_id}' not found for case '{case_id}'"
            )
        return conv
    conv = q.order_by(Conversation.is_active.desc(), Conversation.created_at.asc()).first()
    if conv is None:
        raise NotFoundError(message=f"No conversation found for case '{case_id}'")
    return conv


def list_cases(
    db: Session,
    *,
    status: str | None = None,
    classification: str | None = None,
    search: str | None = None,
    actor: ActorContext | None = None,
) -> list[CaseSummaryDTO]:
    q = db.query(Case)
    if status:
        q = q.filter(Case.status == status)
    if classification:
        q = q.filter(Case.current_classification == classification)
    cases = q.order_by(Case.updated_at.desc()).all()

    if actor is not None and actor.role != "admin":
        cases = [
            c
            for c in cases
            if getattr(c, "visibility", "team") != "restricted"
            or c.requester_identity == actor.identity
            or getattr(c, "owner_identity", None) == actor.identity
        ]

    if search:
        needle = search.strip().lower()
        cases = [
            c
            for c in cases
            if needle in c.reference_code.lower()
            or needle in c.title.lower()
            or needle in c.original_request.lower()
        ]

    return [to_case_summary_dto(c) for c in cases]


def to_case_summary_dto(case: Case) -> CaseSummaryDTO:
    return CaseSummaryDTO(
        id=case.id,
        reference_code=case.reference_code,
        title=case.title,
        original_request=case.original_request,
        requester_identity=case.requester_identity,
        owner_identity=getattr(case, "owner_identity", None),
        visibility=getattr(case, "visibility", "team"),
        resolution_status=getattr(case, "resolution_status", None),
        resolved_by_identity=getattr(case, "resolved_by_identity", None),
        resolved_at=getattr(case, "resolved_at", None),
        current_classification=case.current_classification,
        classification_subtype=case.classification_subtype,
        classification_provisional=case.classification_provisional,
        status=case.status,
        priority=case.priority,
        priority_justification=case.priority_justification,
        context_summary=case.context_summary,
        established_facts=_safe_json_list(case.established_facts_json),
        missing_info=_safe_json_list(case.missing_info_json),
        assumptions_challenged=_safe_json_list(case.assumptions_challenged_json),
        human_review_reason=case.human_review_reason,
        duplicate_of_case_id=case.duplicate_of_case_id,
        version=case.version,
        active_run_id=case.active_run_id,
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


def to_message_dto(msg: Message) -> MessageDTO:
    return MessageDTO(
        id=msg.id,
        conversation_id=msg.conversation_id,
        case_id=msg.case_id,
        sequence_number=msg.sequence_number,
        role=msg.role,
        author_identity=msg.author_identity,
        content=msg.content,
        metadata=_safe_json_dict(msg.metadata_json),
        created_at=msg.created_at,
    )


def to_conversation_dto(db: Session, conv: Conversation) -> ConversationDTO:
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.sequence_number.asc())
        .all()
    )
    return ConversationDTO(
        id=conv.id,
        case_id=conv.case_id,
        title=conv.title,
        channel=conv.channel,
        created_by_identity=conv.created_by_identity,
        is_active=conv.is_active,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[to_message_dto(m) for m in messages],
    )


def to_classification_dto(entry: ClassificationHistory) -> ClassificationHistoryDTO:
    return ClassificationHistoryDTO(
        id=entry.id,
        case_id=entry.case_id,
        previous_classification=entry.previous_classification,
        new_classification=entry.new_classification,
        subtype=entry.subtype,
        rationale=entry.rationale,
        supporting_evidence_ids=_safe_json_list(entry.supporting_evidence_ids_json),
        is_provisional=entry.is_provisional,
        confidence=entry.confidence,
        uncertainty_notes=entry.uncertainty_notes,
        source=entry.source,
        created_at=entry.created_at,
    )


def to_evidence_dto(item: Evidence) -> EvidenceDTO:
    return EvidenceDTO(
        id=item.id,
        case_id=item.case_id,
        evidence_type=item.evidence_type,
        source=item.source,
        content=item.content,
        provenance=item.provenance,
        verification_status=item.verification_status,
        retrieved_at=item.retrieved_at,
        metadata=_safe_json_dict(item.metadata_json),
    )


def to_tool_execution_dto(rec: ToolExecutionRecord) -> ToolExecutionDTO:
    return ToolExecutionDTO(
        id=rec.id,
        agent_run_id=rec.agent_run_id,
        case_id=rec.case_id,
        tool_name=rec.tool_name,
        arguments=_safe_json_dict(rec.arguments_json) or {},
        result=_safe_json_dict(rec.result_json),
        success=rec.success,
        error_message=rec.error_message,
        duration_ms=rec.duration_ms,
        is_mock=rec.is_mock,
        created_at=rec.created_at,
    )


def to_agent_run_dto(db: Session, run: AgentRun) -> AgentRunDTO:
    traces = (
        db.query(ToolExecutionRecord)
        .filter(ToolExecutionRecord.agent_run_id == run.id)
        .order_by(ToolExecutionRecord.created_at.asc())
        .all()
    )
    return AgentRunDTO(
        id=run.id,
        case_id=run.case_id,
        conversation_id=run.conversation_id,
        status=run.status,
        provider=run.provider,
        model=run.model,
        started_at=run.started_at,
        completed_at=run.completed_at,
        iterations=run.iterations,
        tool_calls_count=run.tool_calls_count,
        prompt_tokens=run.prompt_tokens,
        completion_tokens=run.completion_tokens,
        total_tokens=run.total_tokens,
        latency_ms=run.latency_ms,
        error_code=run.error_code,
        error_message=run.error_message,
        stop_reason=run.stop_reason,
        tool_executions=[to_tool_execution_dto(t) for t in traces],
    )


def to_workspace_dto(ws: EngineeringWorkspace) -> EngineeringWorkspaceDTO:
    return EngineeringWorkspaceDTO(
        id=ws.id,
        case_id=ws.case_id,
        workspace_path=ws.workspace_path,
        baseline_hash=ws.baseline_hash,
        current_hash=ws.current_hash,
        status=ws.status,
        git_branch=ws.git_branch,
        fault_injection_enabled=ws.fault_injection_enabled,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
    )


def to_patch_dto(p: PatchAttempt) -> PatchAttemptDTO:
    return PatchAttemptDTO(
        id=p.id,
        investigation_id=p.investigation_id,
        case_id=p.case_id,
        attempt_number=p.attempt_number,
        baseline_hash=p.baseline_hash,
        proposed_diff=p.proposed_diff,
        patch_signature=p.patch_signature,
        rationale=p.rationale,
        expected_impact=p.expected_impact,
        supporting_evidence_ids=_safe_json_list(p.supporting_evidence_ids_json),
        affected_files=_safe_json_list(p.affected_files_json),
        validation_status=p.validation_status,
        validation_error=p.validation_error,
        application_status=p.application_status,
        rollback_status=p.rollback_status,
        pre_patch_hash=p.pre_patch_hash,
        post_rollback_hash=p.post_rollback_hash,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


def to_test_execution_dto(t: TestExecution) -> EngineeringTestExecutionDTO:
    return EngineeringTestExecutionDTO(
        id=t.id,
        investigation_id=t.investigation_id,
        case_id=t.case_id,
        patch_attempt_id=t.patch_attempt_id,
        target_type=t.target_type,
        command_identifier=t.command_identifier,
        exit_code=t.exit_code,
        stdout=t.stdout,
        stderr=t.stderr,
        passed_count=t.passed_count,
        failed_count=t.failed_count,
        error_count=t.error_count,
        skipped_count=t.skipped_count,
        duration_ms=t.duration_ms,
        timed_out=t.timed_out,
        execution_environment=t.execution_environment,
        fault_injection_active=t.fault_injection_active,
        created_at=t.created_at,
    )


def to_review_dto(r: EngineeringReview) -> EngineeringReviewDTO:
    return EngineeringReviewDTO(
        id=r.id,
        investigation_id=r.investigation_id,
        case_id=r.case_id,
        patch_attempt_id=r.patch_attempt_id,
        approval_status=r.approval_status,
        approver_identity=r.approver_identity,
        decision_notes=r.decision_notes,
        git_branch=r.git_branch,
        commit_sha=r.commit_sha,
        git_diff=r.git_diff,
        pr_url=r.pr_url,
        integration_status=r.integration_status,
        failure_details=r.failure_details,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


def to_escalation_dto(e: EscalationRecord) -> EscalationDTO:
    return EscalationDTO(
        id=e.id,
        case_id=e.case_id,
        investigation_id=e.investigation_id,
        reason=e.reason,
        business_impact=e.business_impact,
        reproduction_steps=e.reproduction_steps,
        evidence_ids=_safe_json_list(e.evidence_ids_json),
        attempted_patch_ids=_safe_json_list(e.attempted_patch_ids_json),
        test_failure_summary=e.test_failure_summary,
        remaining_uncertainties=e.remaining_uncertainties,
        recommended_actions=e.recommended_actions,
        status=e.status,
        created_at=e.created_at,
        updated_at=e.updated_at,
    )


def to_investigation_dto(db: Session, inv: EngineeringInvestigation) -> EngineeringInvestigationDTO:
    patches = (
        db.query(PatchAttempt)
        .filter(PatchAttempt.investigation_id == inv.id)
        .order_by(PatchAttempt.attempt_number.asc())
        .all()
    )
    tests = (
        db.query(TestExecution)
        .filter(TestExecution.investigation_id == inv.id)
        .order_by(TestExecution.created_at.asc())
        .all()
    )
    reviews = (
        db.query(EngineeringReview)
        .filter(EngineeringReview.investigation_id == inv.id)
        .order_by(EngineeringReview.created_at.asc())
        .all()
    )
    escalations = (
        db.query(EscalationRecord)
        .filter(EscalationRecord.investigation_id == inv.id)
        .order_by(EscalationRecord.created_at.asc())
        .all()
    )
    return EngineeringInvestigationDTO(
        id=inv.id,
        case_id=inv.case_id,
        workspace_id=inv.workspace_id,
        expected_behaviour=inv.expected_behaviour,
        actual_behaviour=inv.actual_behaviour,
        reproduction_status=inv.reproduction_status,
        investigation_summary=inv.investigation_summary,
        root_cause_hypothesis=inv.root_cause_hypothesis,
        supporting_evidence_ids=_safe_json_list(inv.supporting_evidence_ids_json),
        status=inv.status,
        patch_attempts_count=inv.patch_attempts_count,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
        patch_attempts=[to_patch_dto(p) for p in patches],
        test_executions=[to_test_execution_dto(t) for t in tests],
        reviews=[to_review_dto(r) for r in reviews],
        escalations=[to_escalation_dto(e) for e in escalations],
    )


def build_case_detail(db: Session, case: Case) -> CaseDetailDTO:
    conv = (
        db.query(Conversation)
        .filter(Conversation.case_id == case.id)
        .order_by(Conversation.is_active.desc(), Conversation.created_at.asc())
        .first()
    )
    history = (
        db.query(ClassificationHistory)
        .filter(ClassificationHistory.case_id == case.id)
        .order_by(ClassificationHistory.created_at.asc())
        .all()
    )
    evidence_items = (
        db.query(Evidence)
        .filter(Evidence.case_id == case.id)
        .order_by(Evidence.retrieved_at.asc())
        .all()
    )
    runs = (
        db.query(AgentRun)
        .filter(AgentRun.case_id == case.id)
        .order_by(AgentRun.started_at.desc())
        .all()
    )
    ws = (
        db.query(EngineeringWorkspace)
        .filter(EngineeringWorkspace.case_id == case.id)
        .one_or_none()
    )
    inv = (
        db.query(EngineeringInvestigation)
        .filter(EngineeringInvestigation.case_id == case.id)
        .order_by(EngineeringInvestigation.created_at.desc())
        .first()
    )
    return CaseDetailDTO(
        case=to_case_summary_dto(case),
        active_conversation=to_conversation_dto(db, conv) if conv else None,
        classification_history=[to_classification_dto(h) for h in history],
        evidence=[to_evidence_dto(e) for e in evidence_items],
        agent_runs=[to_agent_run_dto(db, r) for r in runs],
        engineering_workspace=to_workspace_dto(ws) if ws else None,
        engineering_investigation=to_investigation_dto(db, inv) if inv else None,
        product_requirement=to_product_requirement_detail_dto(db, case.id),
    )


def list_knowledge_records(
    db: Session,
    *,
    query: str | None = None,
    category: str | None = None,
    include_inactive: bool = False,
) -> list[KnowledgeRecordDTO]:
    q = db.query(KnowledgeRecord)
    if not include_inactive:
        q = q.filter(KnowledgeRecord.status == KnowledgeStatus.ACTIVE.value)
    if category:
        q = q.filter(KnowledgeRecord.category == category)
    rows = q.order_by(KnowledgeRecord.title.asc()).all()
    if query:
        needle = query.strip().lower()
        rows = [
            r
            for r in rows
            if needle in r.title.lower()
            or needle in r.content.lower()
            or needle in r.tags_json.lower()
        ]
    return [
        KnowledgeRecordDTO(
            id=r.id,
            slug=r.slug,
            title=r.title,
            category=r.category,
            content=r.content,
            source_provenance=r.source_provenance,
            is_sample_sandbox=r.is_sample_sandbox,
            version=r.version,
            status=r.status,
            current_version_id=getattr(r, "current_version_id", None),
            verification_status=getattr(r, "verification_status", "verified"),
            conflict_notes=getattr(r, "conflict_notes", None),
            approved_by_identity=getattr(r, "approved_by_identity", None),
            tags=_safe_json_list(r.tags_json),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]
