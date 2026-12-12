"""Phase 3 typed, permission-checked product management tools for discovery, PRDs, conflicts, approvals, and tickets."""

import json
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models import (
    Case,
    KnowledgeRecord,
    Message,
    PRDVersion,
    ProductRequirement,
    RequirementConflict,
    RequirementDecision,
    ToolExecutionRecord,
)
from app.models.enums import CaseStatus, KnowledgeStatus, MessageRole
from app.schemas.product import GenerateTicketsItemInput, StructuredPRDSchema
from app.services.product_service import (
    create_immutable_prd_version,
    get_or_create_product_requirement,
    generate_tickets_for_approved_prd,
    request_approval_for_current_prd,
    to_conflict_dto,
    to_decision_dto,
    verify_evidence_ids,
)
from app.services.workflow import validate_transition


# --- Typed Input Schemas ---


class RetrieveProductContextInput(BaseModel):
    include_prd_content: bool = Field(default=False)


class RetrieveExistingCapabilitiesInput(BaseModel):
    area: str = Field(min_length=2, max_length=200)
    limit: int = Field(default=5, ge=1, le=10)


class RecordRequirementDecisionInput(BaseModel):
    statement: str = Field(min_length=8, max_length=1500)
    category: Literal["scope", "access_control", "workflow", "constraint", "metric", "general"] = "general"
    stakeholder_identity: str | None = Field(default=None, max_length=150)
    source_message_id: str | None = Field(default=None, max_length=36)
    supporting_evidence_ids: list[str] = Field(default_factory=list, max_length=10)
    title: str | None = Field(default=None, max_length=255)
    business_objective: str | None = Field(default=None, max_length=1500)


class GeneratePRDInput(BaseModel):
    title: str = Field(min_length=5, max_length=255)
    business_objective: str = Field(min_length=10, max_length=2000)
    content: StructuredPRDSchema
    change_summary: str = Field(default="Initial structured PRD draft", min_length=5, max_length=1000)
    supporting_evidence_ids: list[str] = Field(min_length=1, max_length=30)


class RevisePRDInput(BaseModel):
    content: StructuredPRDSchema
    change_summary: str = Field(min_length=5, max_length=1000)
    supporting_evidence_ids: list[str] = Field(min_length=1, max_length=30)
    material_change: bool = Field(default=True)
    expected_requirement_version: int | None = Field(default=None, ge=1)


class DetectRequirementConflictInput(BaseModel):
    candidate_statement: str = Field(min_length=8, max_length=1500)
    stakeholder_identity: str | None = Field(default=None, max_length=150)


class RecordRequirementConflictInput(BaseModel):
    existing_decision_id: str | None = Field(default=None, max_length=36)
    existing_statement: str = Field(min_length=8, max_length=1500)
    conflicting_statement: str = Field(min_length=8, max_length=1500)
    stakeholder_a_identity: str = Field(min_length=3, max_length=150)
    stakeholder_b_identity: str = Field(min_length=3, max_length=150)
    source_message_a_id: str | None = Field(default=None, max_length=36)
    source_message_b_id: str | None = Field(default=None, max_length=36)
    explanation: str = Field(min_length=10, max_length=2000)
    business_implications: str = Field(min_length=10, max_length=1500)
    technical_implications: str = Field(min_length=10, max_length=1500)
    resolution_options: list[str] = Field(min_length=2, max_length=6)
    severity: Literal["material", "minor"] = "material"


class ProposeConflictResolutionInput(BaseModel):
    conflict_id: str = Field(min_length=8, max_length=36)
    resolution_options: list[str] = Field(min_length=2, max_length=6)
    business_implications: str | None = Field(default=None, max_length=1500)
    technical_implications: str | None = Field(default=None, max_length=1500)


class RequestPRDApprovalInput(BaseModel):
    required_role: Literal["product_manager", "stakeholder", "admin"] = "product_manager"
    summary: str = Field(min_length=8, max_length=1000)


class GenerateEngineeringTicketsInput(BaseModel):
    prd_version_id: str | None = Field(default=None, max_length=36)
    tickets: list[GenerateTicketsItemInput] = Field(min_length=1, max_length=12)


# --- Helpers ---


def _latest_user_message_for_stakeholder(
    ctx: Any, stakeholder_identity: str | None
) -> Message | None:
    q = ctx.db.query(Message).filter(
        Message.case_id == ctx.case.id,
        Message.role == MessageRole.USER.value,
    )
    if stakeholder_identity:
        q = q.filter(Message.author_identity == stakeholder_identity)
    return q.order_by(Message.sequence_number.desc()).first()


def _ensure_product_discovery_status(case: Case) -> None:
    if case.status in (
        CaseStatus.READY_FOR_PRODUCT_PLANNING.value,
        CaseStatus.CLASSIFIED.value,
        CaseStatus.GATHERING_CONTEXT.value,
        CaseStatus.AWAITING_USER.value,
    ):
        validated = validate_transition(
            case.status, CaseStatus.PRODUCT_DISCOVERY.value, initiated_by_llm=True
        )
        case.status = validated.value


# --- Tool Handlers ---


def handle_retrieve_product_context(ctx: Any, args: RetrieveProductContextInput) -> dict[str, Any]:
    req = (
        ctx.db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == ctx.case.id)
        .one_or_none()
    )
    user_msgs = (
        ctx.db.query(Message)
        .filter(Message.case_id == ctx.case.id, Message.role == MessageRole.USER.value)
        .order_by(Message.sequence_number.asc())
        .all()
    )
    stakeholder_messages = [
        {
            "message_id": m.id,
            "seq": m.sequence_number,
            "author_identity": m.author_identity,
            "content": m.content[:400],
        }
        for m in user_msgs[-10:]
    ]
    if req is None:
        return {
            "has_product_requirement": False,
            "case_status": ctx.case.status,
            "stakeholder_messages": stakeholder_messages,
        }

    decisions = (
        ctx.db.query(RequirementDecision)
        .filter(RequirementDecision.requirement_id == req.id)
        .order_by(RequirementDecision.created_at.asc())
        .all()
    )
    conflicts = (
        ctx.db.query(RequirementConflict)
        .filter(RequirementConflict.requirement_id == req.id)
        .order_by(RequirementConflict.created_at.desc())
        .all()
    )
    current_prd = (
        ctx.db.query(PRDVersion).filter(PRDVersion.id == req.current_version_id).one_or_none()
        if req.current_version_id
        else None
    )

    out: dict[str, Any] = {
        "has_product_requirement": True,
        "requirement_id": req.id,
        "requirement_version": req.version,
        "title": req.title,
        "status": req.status,
        "current_version_number": req.current_version_number,
        "current_version_id": req.current_version_id,
        "latest_approval_status": current_prd.approval_status if current_prd else None,
        "agreed_decisions": [
            {
                "decision_id": d.id,
                "status": d.status,
                "category": d.category,
                "stakeholder": d.stakeholder_identity,
                "statement": d.statement,
                "source_message_id": d.source_message_id,
            }
            for d in decisions
        ],
        "conflicts": [
            {
                "conflict_id": c.id,
                "resolution_status": c.resolution_status,
                "severity": c.severity,
                "existing_statement": c.existing_statement,
                "conflicting_statement": c.conflicting_statement,
                "approved_resolution": c.approved_resolution,
            }
            for c in conflicts
        ],
        "stakeholder_messages": stakeholder_messages,
    }
    if args.include_prd_content and current_prd is not None:
        out["current_prd_content"] = json.loads(current_prd.content_json)
    return out


def handle_retrieve_existing_capabilities(
    ctx: Any, args: RetrieveExistingCapabilitiesInput
) -> dict[str, Any]:
    area_tokens = {tok for tok in args.area.lower().split() if len(tok) >= 2}
    active_docs = (
        ctx.db.query(KnowledgeRecord)
        .filter(KnowledgeRecord.status == KnowledgeStatus.ACTIVE.value)
        .all()
    )
    scored: list[tuple[int, KnowledgeRecord]] = []
    for doc in active_docs:
        haystack = f"{doc.title} {doc.content} {doc.tags_json}".lower()
        score = sum(1 for tok in area_tokens if tok in haystack)
        if "capability" in doc.source_provenance or "doc" in doc.source_provenance:
            score += 1
        if score > 0:
            scored.append((score, doc))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    matched = [
        {
            "id": d.id,
            "slug": d.slug,
            "title": d.title,
            "source_provenance": d.source_provenance,
            "content": d.content[:700],
        }
        for _, d in scored[: args.limit]
    ]

    # Grounded inventory of actual collection sandbox modules/endpoints present in repo
    sandbox_capabilities = [
        {
            "component": "sandbox/collection_app/api.py",
            "endpoints": [
                "GET /health",
                "GET /dashboard/summary",
                "GET /payments",
                "GET /calling/eligibility (08:00-19:00 local window)",
                "GET /reports/collection (JSON totals; no CSV export UI/endpoint yet)",
            ],
        },
        {
            "component": "crm_notes_integration (sandbox knowledge)",
            "notes": "Existing CRM persists structured call wrap-up notes & PTP disposition manually; no automated AI summary or review gate yet.",
        },
    ]
    return {
        "area": args.area,
        "knowledge_matches_count": len(matched),
        "knowledge_capabilities": matched,
        "sandbox_system_inventory": sandbox_capabilities,
    }


def handle_record_requirement_decision(
    ctx: Any, args: RecordRequirementDecisionInput
) -> dict[str, Any]:
    stakeholder = (args.stakeholder_identity or ctx.actor.identity).strip()
    req = get_or_create_product_requirement(
        ctx.db,
        case=ctx.case,
        owner_identity=ctx.actor.identity,
        title=args.title,
        business_objective=args.business_objective,
        stakeholder_identity=stakeholder,
    )
    _ensure_product_discovery_status(ctx.case)

    valid_evidence = verify_evidence_ids(ctx.db, ctx.case.id, args.supporting_evidence_ids)
    source_msg_id = args.source_message_id
    if not source_msg_id:
        msg = _latest_user_message_for_stakeholder(ctx, stakeholder) or _latest_user_message_for_stakeholder(ctx, None)
        source_msg_id = msg.id if msg else None

    dec = RequirementDecision(
        requirement_id=req.id,
        case_id=ctx.case.id,
        prd_version_id=req.current_version_id,
        statement=args.statement.strip(),
        category=args.category,
        stakeholder_identity=stakeholder,
        source_message_id=source_msg_id,
        supporting_evidence_ids_json=json.dumps(valid_evidence),
        status="agreed",
    )
    ctx.db.add(dec)
    ctx.db.flush()
    return {
        "requirement_id": req.id,
        "decision_id": dec.id,
        "status": dec.status,
        "stakeholder_identity": dec.stakeholder_identity,
        "source_message_id": dec.source_message_id,
        "statement": dec.statement,
    }


def handle_generate_prd(ctx: Any, args: GeneratePRDInput) -> dict[str, Any]:
    # Token-efficiency guard: prevent creating multiple PRD versions in a single agent run
    already_in_run = (
        ctx.db.query(ToolExecutionRecord.id)
        .filter(
            ToolExecutionRecord.agent_run_id == ctx.agent_run_id,
            ToolExecutionRecord.tool_name.in_(["generate_prd", "revise_prd"]),
            ToolExecutionRecord.success.is_(True),
        )
        .first()
    )
    if already_in_run is not None:
        raise ValueError(
            "A PRD version was already created or revised in this run. Proceed to request_prd_approval or finish your turn."
        )

    req = get_or_create_product_requirement(
        ctx.db,
        case=ctx.case,
        owner_identity=ctx.actor.identity,
        title=args.title,
        business_objective=args.business_objective,
    )
    req.title = args.title.strip()[:255]
    req.business_objective = args.business_objective.strip()

    prd = create_immutable_prd_version(
        ctx.db,
        case=ctx.case,
        req=req,
        content=args.content,
        change_summary=args.change_summary,
        author_identity=f"agent:{ctx.actor.identity}",
        supporting_evidence_ids=args.supporting_evidence_ids,
        expected_requirement_version=None,
        material_change=True,
    )
    return {
        "requirement_id": req.id,
        "requirement_version": req.version,
        "prd_version_id": prd.id,
        "version_number": prd.version_number,
        "approval_status": prd.approval_status,
        "has_unresolved_material_gaps": prd.has_unresolved_material_gaps,
        "case_status": ctx.case.status,
    }


def handle_revise_prd(ctx: Any, args: RevisePRDInput) -> dict[str, Any]:
    already_in_run = (
        ctx.db.query(ToolExecutionRecord.id)
        .filter(
            ToolExecutionRecord.agent_run_id == ctx.agent_run_id,
            ToolExecutionRecord.tool_name.in_(["generate_prd", "revise_prd"]),
            ToolExecutionRecord.success.is_(True),
        )
        .first()
    )
    if already_in_run is not None:
        raise ValueError(
            "A PRD version was already created or revised in this run. Avoid redundant revisions in one turn."
        )

    req = (
        ctx.db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == ctx.case.id)
        .one_or_none()
    )
    if req is None:
        raise ValueError("No ProductRequirement exists yet on this case; call generate_prd first.")

    prd = create_immutable_prd_version(
        ctx.db,
        case=ctx.case,
        req=req,
        content=args.content,
        change_summary=args.change_summary,
        author_identity=f"agent:{ctx.actor.identity}",
        supporting_evidence_ids=args.supporting_evidence_ids,
        expected_requirement_version=args.expected_requirement_version,
        material_change=args.material_change,
    )
    return {
        "requirement_id": req.id,
        "requirement_version": req.version,
        "prd_version_id": prd.id,
        "version_number": prd.version_number,
        "previous_version_id": prd.previous_version_id,
        "approval_status": prd.approval_status,
        "has_unresolved_material_gaps": prd.has_unresolved_material_gaps,
        "case_status": ctx.case.status,
    }


def handle_detect_requirement_conflict(
    ctx: Any, args: DetectRequirementConflictInput
) -> dict[str, Any]:
    req = (
        ctx.db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == ctx.case.id)
        .one_or_none()
    )
    if req is None:
        return {
            "has_existing_decisions": False,
            "agreed_decisions": [],
            "unresolved_conflicts": [],
            "guidance": "No prior agreed requirement decisions exist yet.",
        }

    agreed = (
        ctx.db.query(RequirementDecision)
        .filter(
            RequirementDecision.requirement_id == req.id,
            RequirementDecision.status == "agreed",
        )
        .order_by(RequirementDecision.created_at.asc())
        .all()
    )
    unresolved = (
        ctx.db.query(RequirementConflict)
        .filter(
            RequirementConflict.requirement_id == req.id,
            RequirementConflict.resolution_status == "unresolved",
        )
        .all()
    )
    latest_msg = _latest_user_message_for_stakeholder(ctx, args.stakeholder_identity) or _latest_user_message_for_stakeholder(ctx, None)
    return {
        "requirement_id": req.id,
        "has_existing_decisions": len(agreed) > 0,
        "candidate_statement": args.candidate_statement,
        "candidate_stakeholder": args.stakeholder_identity or (latest_msg.author_identity if latest_msg else ctx.actor.identity),
        "candidate_source_message_id": latest_msg.id if latest_msg else None,
        "agreed_decisions": [to_decision_dto(d).model_dump(mode="json") for d in agreed],
        "unresolved_conflicts": [to_conflict_dto(c).model_dump(mode="json") for c in unresolved],
        "guidance": (
            "Evaluate semantically whether candidate_statement contradicts an agreed decision "
            "(vs. merely refining or adding complementary scope). If contradictory, call "
            "record_requirement_conflict without overwriting existing agreed decisions."
        ),
    }


def handle_record_requirement_conflict(
    ctx: Any, args: RecordRequirementConflictInput
) -> dict[str, Any]:
    req = get_or_create_product_requirement(
        ctx.db,
        case=ctx.case,
        owner_identity=ctx.actor.identity,
        stakeholder_identity=args.stakeholder_b_identity,
    )
    if args.stakeholder_a_identity not in req.stakeholder_identities_json:
        get_or_create_product_requirement(
            ctx.db,
            case=ctx.case,
            owner_identity=ctx.actor.identity,
            stakeholder_identity=args.stakeholder_a_identity,
        )

    existing_dec_id = args.existing_decision_id
    src_a = args.source_message_a_id
    if existing_dec_id:
        dec = (
            ctx.db.query(RequirementDecision)
            .filter(
                RequirementDecision.id == existing_dec_id,
                RequirementDecision.requirement_id == req.id,
            )
            .one_or_none()
        )
        if dec is None:
            raise ValueError(f"existing_decision_id '{existing_dec_id}' not found on requirement")
        if not src_a:
            src_a = dec.source_message_id

    src_b = args.source_message_b_id
    if not src_b:
        msg_b = _latest_user_message_for_stakeholder(ctx, args.stakeholder_b_identity) or _latest_user_message_for_stakeholder(ctx, None)
        src_b = msg_b.id if msg_b else None

    conflict = RequirementConflict(
        requirement_id=req.id,
        prd_version_id=req.current_version_id,
        case_id=ctx.case.id,
        existing_decision_id=existing_dec_id,
        existing_statement=args.existing_statement.strip(),
        conflicting_statement=args.conflicting_statement.strip(),
        stakeholder_a_identity=args.stakeholder_a_identity.strip(),
        stakeholder_b_identity=args.stakeholder_b_identity.strip(),
        source_message_a_id=src_a,
        source_message_b_id=src_b,
        explanation=args.explanation.strip(),
        business_implications=args.business_implications.strip(),
        technical_implications=args.technical_implications.strip(),
        resolution_options_json=json.dumps([opt.strip() for opt in args.resolution_options if opt.strip()]),
        severity=args.severity,
        resolution_status="unresolved",
    )
    ctx.db.add(conflict)

    if args.severity == "material":
        req.status = "conflict"
        validated = validate_transition(
            ctx.case.status, CaseStatus.REQUIREMENT_CONFLICT.value, initiated_by_llm=True
        )
        ctx.case.status = validated.value
    ctx.db.flush()

    return {
        "conflict_id": conflict.id,
        "requirement_id": req.id,
        "severity": conflict.severity,
        "resolution_status": conflict.resolution_status,
        "case_status": ctx.case.status,
        "approval_blocked": conflict.severity == "material",
    }


def handle_propose_conflict_resolution(
    ctx: Any, args: ProposeConflictResolutionInput
) -> dict[str, Any]:
    conflict = (
        ctx.db.query(RequirementConflict)
        .filter(
            RequirementConflict.id == args.conflict_id,
            RequirementConflict.case_id == ctx.case.id,
        )
        .one_or_none()
    )
    if conflict is None:
        raise ValueError(f"Conflict '{args.conflict_id}' not found on case '{ctx.case.id}'")
    conflict.resolution_options_json = json.dumps(
        [opt.strip() for opt in args.resolution_options if opt.strip()]
    )
    if args.business_implications:
        conflict.business_implications = args.business_implications.strip()
    if args.technical_implications:
        conflict.technical_implications = args.technical_implications.strip()
    ctx.db.flush()
    return {
        "conflict_id": conflict.id,
        "resolution_status": conflict.resolution_status,
        "resolution_options": json.loads(conflict.resolution_options_json),
        "human_decision_required": True,
    }


def handle_request_prd_approval(ctx: Any, args: RequestPRDApprovalInput) -> dict[str, Any]:
    req = (
        ctx.db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == ctx.case.id)
        .one_or_none()
    )
    if req is None:
        raise ValueError("No ProductRequirement exists yet; generate a PRD before requesting approval.")

    appr = request_approval_for_current_prd(
        ctx.db,
        case=ctx.case,
        req=req,
        requested_by_identity=f"agent:{ctx.actor.identity}",
        required_role=args.required_role,
    )
    return {
        "approval_id": appr.id,
        "prd_version_id": appr.prd_version_id,
        "version_number": req.current_version_number,
        "status": appr.status,
        "case_status": ctx.case.status,
        "summary": args.summary,
    }


def handle_generate_engineering_tickets(
    ctx: Any, args: GenerateEngineeringTicketsInput
) -> dict[str, Any]:
    req = (
        ctx.db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == ctx.case.id)
        .one_or_none()
    )
    if req is None or not req.current_version_id:
        raise ValueError("No ProductRequirement or PRD version exists on this case.")

    target_prd_id = args.prd_version_id or req.current_version_id
    tickets, created_count = generate_tickets_for_approved_prd(
        ctx.db,
        case=ctx.case,
        req=req,
        prd_version_id=target_prd_id,
        items=args.tickets,
        actor_identity=f"agent:{ctx.actor.identity}",
    )
    return {
        "prd_version_id": target_prd_id,
        "created_count": created_count,
        "total_tickets_for_version": len(tickets),
        "case_status": ctx.case.status,
        "tickets": [
            {
                "ticket_id": t.id,
                "ticket_key": t.ticket_key,
                "title": t.title,
                "priority": t.priority,
                "assigned_role": t.assigned_role,
                "status": t.status,
            }
            for t in tickets
        ],
    }
