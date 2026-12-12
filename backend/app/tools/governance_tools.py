"""Phase 4 validated agent tools for ticket ownership, follow-ups, resolution validation, and versioned knowledge."""

import json
from typing import Any

from pydantic import BaseModel, Field

from app.models import (
    Case,
    EngineeringTicket,
    FollowUp,
    KnowledgeRecord,
    KnowledgeVersion,
    ToolExecutionRecord,
)
from app.models.enums import KnowledgeStatus
from app.services.governance_service import (
    add_ticket_progress,
    assign_ticket,
    create_follow_up,
    get_ticket_detail_dto,
    get_ticket_or_404,
    request_resolution_validation,
    transition_ticket_status,
)
from app.services.knowledge_service import (
    create_knowledge_record,
    flag_knowledge_contradiction,
    get_knowledge_detail,
    propose_knowledge_version,
)


class GetTicketContextInput(BaseModel):
    ticket_id: str | None = Field(
        default=None,
        description="Optional ticket ID or ticket_key; omit to list tickets on the current case.",
    )


class RequestTicketAssignmentInput(BaseModel):
    ticket_id: str = Field(min_length=2, max_length=64)
    owner_identity: str = Field(min_length=2, max_length=255)
    reason: str = Field(min_length=3, max_length=500)


class RecordTicketProgressInput(BaseModel):
    ticket_id: str = Field(min_length=2, max_length=64)
    note: str = Field(min_length=3, max_length=2000)


class RecordTicketBlockerInput(BaseModel):
    ticket_id: str = Field(min_length=2, max_length=64)
    blocker_info: str = Field(min_length=3, max_length=1000)
    blocked_by_ticket_ids: list[str] = Field(default_factory=list, max_length=10)


class CreateFollowUpInput(BaseModel):
    responsible_identity: str = Field(min_length=2, max_length=255)
    reason: str = Field(min_length=5, max_length=1000)
    follow_up_type: str = Field(
        default="stakeholder_clarification",
        min_length=2,
        max_length=64,
    )
    ticket_id: str | None = Field(default=None)
    due_in_hours: int = Field(default=24, ge=0, le=720)


class RequestResolutionValidationInput(BaseModel):
    expected_outcome: str = Field(min_length=5, max_length=2000)
    observed_outcome: str = Field(min_length=5, max_length=2000)
    completion_evidence: str = Field(min_length=5, max_length=2000)
    is_sandbox_validation: bool = Field(default=True)


class RetrieveKnowledgeVersionsInput(BaseModel):
    knowledge_id: str = Field(min_length=2, max_length=128)


class ProposeKnowledgeUpdateInput(BaseModel):
    knowledge_id: str = Field(min_length=2, max_length=128)
    proposed_content: str = Field(min_length=10, max_length=8000)
    source_provenance: str = Field(min_length=3, max_length=255)
    change_reason: str = Field(min_length=5, max_length=1000)


class FlagKnowledgeContradictionInput(BaseModel):
    knowledge_id: str = Field(min_length=2, max_length=128)
    conflict_notes: str = Field(min_length=5, max_length=1500)
    conflicting_source: str | None = Field(default=None, max_length=255)


class RecordResolutionKnowledgeInput(BaseModel):
    title: str = Field(min_length=5, max_length=255)
    category: str = Field(default="historical_case", max_length=64)
    summary_content: str = Field(min_length=15, max_length=6000)
    tags: list[str] = Field(default_factory=list, max_length=12)


def handle_get_ticket_context(ctx: Any, args: GetTicketContextInput) -> dict[str, Any]:
    if args.ticket_id:
        ticket = get_ticket_or_404(ctx.db, args.ticket_id)
        if ticket.case_id != ctx.case.id:
            raise ValueError("Requested ticket does not belong to the active case")
        return get_ticket_detail_dto(ctx.db, ticket).model_dump(mode="json")

    rows = (
        ctx.db.query(EngineeringTicket)
        .filter(EngineeringTicket.case_id == ctx.case.id)
        .order_by(EngineeringTicket.ticket_key.asc())
        .all()
    )
    return {
        "case_id": ctx.case.id,
        "count": len(rows),
        "tickets": [
            {
                "id": t.id,
                "ticket_key": t.ticket_key,
                "title": t.title,
                "status": t.status,
                "owner_identity": t.owner_identity,
                "priority": t.priority,
                "blocker_info": t.blocker_info,
            }
            for t in rows
        ],
    }


def handle_request_ticket_assignment(
    ctx: Any, args: RequestTicketAssignmentInput
) -> dict[str, Any]:
    ticket = get_ticket_or_404(ctx.db, args.ticket_id)
    if ticket.case_id != ctx.case.id:
        raise ValueError("Cannot assign ticket belonging to a different case")
    assign_ticket(
        ctx.db,
        ticket=ticket,
        owner_identity=args.owner_identity,
        actor=ctx.actor,
        reason=args.reason,
    )
    ctx.db.flush()
    return {
        "ticket_id": ticket.id,
        "ticket_key": ticket.ticket_key,
        "status": ticket.status,
        "owner_identity": ticket.owner_identity,
    }


def handle_record_ticket_progress(
    ctx: Any, args: RecordTicketProgressInput
) -> dict[str, Any]:
    ticket = get_ticket_or_404(ctx.db, args.ticket_id)
    if ticket.case_id != ctx.case.id:
        raise ValueError("Cannot update ticket belonging to a different case")
    add_ticket_progress(ctx.db, ticket=ticket, note=args.note, actor=ctx.actor)
    ctx.db.flush()
    return {
        "ticket_id": ticket.id,
        "ticket_key": ticket.ticket_key,
        "status": ticket.status,
        "note_recorded": args.note.strip()[:200],
    }


def handle_record_ticket_blocker(
    ctx: Any, args: RecordTicketBlockerInput
) -> dict[str, Any]:
    ticket = get_ticket_or_404(ctx.db, args.ticket_id)
    if ticket.case_id != ctx.case.id:
        raise ValueError("Cannot update blocker on a ticket belonging to a different case")
    add_ticket_progress(
        ctx.db,
        ticket=ticket,
        note=f"Blocker recorded: {args.blocker_info.strip()}",
        actor=ctx.actor,
        blocker_info=args.blocker_info,
        blocked_by_ticket_ids=args.blocked_by_ticket_ids or None,
    )
    if ticket.status != "blocked":
        transition_ticket_status(
            ctx.db,
            ticket=ticket,
            target_status="blocked",
            reason=args.blocker_info,
            actor=ctx.actor,
            blocker_info=args.blocker_info,
        )
    ctx.db.flush()
    return {
        "ticket_id": ticket.id,
        "ticket_key": ticket.ticket_key,
        "status": ticket.status,
        "blocker_info": ticket.blocker_info,
    }


def handle_create_follow_up(ctx: Any, args: CreateFollowUpInput) -> dict[str, Any]:
    fu = create_follow_up(
        ctx.db,
        case_id=ctx.case.id,
        ticket_id=args.ticket_id,
        responsible_identity=args.responsible_identity,
        reason=args.reason,
        follow_up_type=args.follow_up_type,
        actor=ctx.actor,
        due_in_hours=args.due_in_hours,
    )
    ctx.db.flush()
    return {
        "follow_up_id": fu.id,
        "responsible_identity": fu.responsible_identity,
        "follow_up_type": fu.follow_up_type,
        "due_at": fu.due_at.isoformat(),
        "status": fu.status,
    }


def handle_request_resolution_validation(
    ctx: Any, args: RequestResolutionValidationInput
) -> dict[str, Any]:
    rv = request_resolution_validation(
        ctx.db,
        case=ctx.case,
        expected_outcome=args.expected_outcome,
        observed_outcome=args.observed_outcome,
        completion_evidence=args.completion_evidence,
        is_sandbox_validation=args.is_sandbox_validation,
        actor=ctx.actor,
    )
    ctx.db.flush()
    return {
        "validation_id": rv.id,
        "case_status": ctx.case.status,
        "resolution_status": rv.status,
        "note": "Human stakeholder validation is required before the case can transition to RESOLVED.",
    }


def handle_retrieve_knowledge_versions(
    ctx: Any, args: RetrieveKnowledgeVersionsInput
) -> dict[str, Any]:
    detail = get_knowledge_detail(ctx.db, args.knowledge_id)
    return {
        "record": {
            "id": detail.record.id,
            "slug": detail.record.slug,
            "title": detail.record.title,
            "status": detail.record.status,
            "verification_status": detail.record.verification_status,
            "conflict_notes": detail.record.conflict_notes,
        },
        "versions": [
            {
                "version_id": v.id,
                "version_number": v.version_number,
                "status": v.status,
                "verification_status": v.verification_status,
                "source_provenance": v.source_provenance,
                "author_identity": v.author_identity,
                "content": v.content[:800],
            }
            for v in detail.versions
        ],
    }


def handle_propose_knowledge_update(
    ctx: Any, args: ProposeKnowledgeUpdateInput
) -> dict[str, Any]:
    # Agent proposals NEVER auto-activate authoritative policies; human review required
    ver = propose_knowledge_version(
        ctx.db,
        knowledge_id=args.knowledge_id,
        content=args.proposed_content,
        source_provenance=f"{args.source_provenance}|agent_run:{ctx.agent_run_id}",
        change_reason=args.change_reason,
        actor=ctx.actor,
        auto_activate_if_authorized=False,
    )
    ctx.db.flush()
    return {
        "knowledge_id": ver.knowledge_record_id,
        "version_id": ver.id,
        "version_number": ver.version_number,
        "status": ver.status,
        "requires_human_approval": True,
    }


def handle_flag_knowledge_contradiction(
    ctx: Any, args: FlagKnowledgeContradictionInput
) -> dict[str, Any]:
    rec = flag_knowledge_contradiction(
        ctx.db,
        knowledge_id=args.knowledge_id,
        conflict_notes=args.conflict_notes,
        actor=ctx.actor,
        conflicting_source=args.conflicting_source or f"case:{ctx.case.reference_code}",
    )
    ctx.db.flush()
    return {
        "knowledge_id": rec.id,
        "slug": rec.slug,
        "status": rec.status,
        "conflict_notes": rec.conflict_notes,
    }


def handle_record_resolution_knowledge(
    ctx: Any, args: RecordResolutionKnowledgeInput
) -> dict[str, Any]:
    # Require explicit human review before proposed resolution knowledge becomes active
    rec = create_knowledge_record(
        ctx.db,
        title=args.title,
        category=args.category,
        content=args.summary_content,
        source_provenance=f"case:{ctx.case.reference_code}|agent_run:{ctx.agent_run_id}",
        tags=args.tags or ["resolution-learning", ctx.case.current_classification],
        is_sample_sandbox=True,
        actor=ctx.actor,
        initial_status=KnowledgeStatus.PROPOSED.value,
    )
    ctx.db.flush()
    return {
        "knowledge_id": rec.id,
        "slug": rec.slug,
        "status": rec.status,
        "requires_human_approval": True,
    }
