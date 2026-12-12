"""Deterministic Phase 3 product management, PRD versioning, conflict resolution, approval, and ticket services."""

import hashlib
import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.identity import ActorContext
from app.core.logging import request_id_ctx
from app.models import (
    Approval,
    AuditEvent,
    Case,
    EngineeringTicket,
    Evidence,
    PRDVersion,
    ProductRequirement,
    RequirementConflict,
    RequirementDecision,
    TicketStatusHistory,
)
from app.models.base import utc_now
from app.models.enums import CaseStatus
from app.schemas.product import (
    ApprovalDTO,
    EngineeringTicketDTO,
    GenerateTicketsItemInput,
    PRDVersionDTO,
    ProductRequirementDetailDTO,
    ProductRequirementListItemDTO,
    RequirementConflictDTO,
    RequirementDecisionDTO,
    StructuredPRDSchema,
    TicketProgressNoteDTO,
)
from app.services.workflow import validate_transition


def _load_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except json.JSONDecodeError:
        pass
    return []


def _record_audit(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict[str, Any],
) -> None:
    db.add(
        AuditEvent(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details_json=json.dumps(details, default=str),
            request_id=request_id_ctx.get(),
        )
    )


def get_or_create_product_requirement(
    db: Session,
    *,
    case: Case,
    owner_identity: str,
    title: str | None = None,
    business_objective: str | None = None,
    stakeholder_identity: str | None = None,
) -> ProductRequirement:
    req = (
        db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == case.id)
        .one_or_none()
    )
    if req is None:
        stakeholders = [owner_identity]
        if stakeholder_identity and stakeholder_identity not in stakeholders:
            stakeholders.append(stakeholder_identity)
        req = ProductRequirement(
            case_id=case.id,
            title=(title or case.title)[:255],
            business_objective=(business_objective or case.original_request),
            owner_identity=owner_identity,
            stakeholder_identities_json=json.dumps(stakeholders),
            status="discovering",
        )
        db.add(req)
        db.flush()
    else:
        stakeholders = _load_json_list(req.stakeholder_identities_json)
        changed = False
        for ident in (owner_identity, stakeholder_identity):
            if ident and ident not in stakeholders:
                stakeholders.append(ident)
                changed = True
        if changed:
            req.stakeholder_identities_json = json.dumps(stakeholders)
        if title and title.strip() and req.title == case.title:
            req.title = title.strip()[:255]
        if business_objective and business_objective.strip() and req.business_objective == case.original_request:
            req.business_objective = business_objective.strip()
    return req


def verify_evidence_ids(db: Session, case_id: str, evidence_ids: list[str]) -> list[str]:
    cleaned = [eid.strip() for eid in evidence_ids if eid and eid.strip()]
    if not cleaned:
        return []
    found = (
        db.query(Evidence.id)
        .filter(Evidence.case_id == case_id, Evidence.id.in_(cleaned))
        .all()
    )
    found_set = {row[0] for row in found}
    missing = [eid for eid in cleaned if eid not in found_set]
    if missing:
        raise AppError(
            message=f"Evidence IDs not found on case '{case_id}': {missing}",
            code="INVALID_EVIDENCE_REFERENCE",
            status_code=400,
        )
    return cleaned


def create_immutable_prd_version(
    db: Session,
    *,
    case: Case,
    req: ProductRequirement,
    content: StructuredPRDSchema,
    change_summary: str,
    author_identity: str,
    supporting_evidence_ids: list[str],
    expected_requirement_version: int | None = None,
    material_change: bool = True,
) -> PRDVersion:
    if expected_requirement_version is not None and req.version != expected_requirement_version:
        raise AppError(
            message=(
                f"Stale product requirement version: expected v{expected_requirement_version}, "
                f"current is v{req.version}"
            ),
            code="STALE_REQUIREMENT_VERSION",
            status_code=409,
        )

    valid_evidence = verify_evidence_ids(db, case.id, supporting_evidence_ids)
    # Also ensure content.evidence_references exists and merge verified IDs
    prev_version_id = req.current_version_id
    next_version_number = req.current_version_number + 1

    # Invalidate prior pending or approved versions/approvals when a material revision supersedes them
    if prev_version_id:
        prior_versions = (
            db.query(PRDVersion)
            .filter(PRDVersion.requirement_id == req.id)
            .all()
        )
        for pv in prior_versions:
            if pv.approval_status in ("draft", "awaiting_approval") or (
                material_change and pv.approval_status == "approved"
            ):
                pv.approval_status = "superseded"
        if material_change:
            prior_approvals = (
                db.query(Approval)
                .filter(
                    Approval.requirement_id == req.id,
                    Approval.status.in_(["pending", "approved"]),
                )
                .all()
            )
            for appr in prior_approvals:
                appr.status = "invalidated"
                appr.decision_comments = (
                    (appr.decision_comments + " | " if appr.decision_comments else "")
                    + f"Invalidated by material PRD v{next_version_number}"
                )

    prd_version = PRDVersion(
        requirement_id=req.id,
        case_id=case.id,
        version_number=next_version_number,
        previous_version_id=prev_version_id,
        content_json=content.model_dump_json(),
        change_summary=change_summary.strip(),
        author_identity=author_identity,
        supporting_evidence_ids_json=json.dumps(valid_evidence),
        approval_status="draft",
        has_unresolved_material_gaps=bool(content.unresolved_material_gaps),
    )
    db.add(prd_version)
    db.flush()

    req.current_version_number = next_version_number
    req.current_version_id = prd_version.id
    req.version += 1

    unresolved_conflicts = (
        db.query(RequirementConflict)
        .filter(
            RequirementConflict.requirement_id == req.id,
            RequirementConflict.resolution_status == "unresolved",
            RequirementConflict.severity == "material",
        )
        .count()
    )
    if unresolved_conflicts == 0:
        req.status = "drafted"
        if case.status not in (
            CaseStatus.REQUIREMENT_CONFLICT.value,
            CaseStatus.PRD_DRAFTED.value,
        ):
            target = validate_transition(
                case.status, CaseStatus.PRD_DRAFTED.value, initiated_by_llm=True
            )
            case.status = target.value

    _record_audit(
        db,
        action="prd.version_created",
        entity_type="prd_version",
        entity_id=prd_version.id,
        details={
            "case_id": case.id,
            "version_number": next_version_number,
            "author": author_identity,
            "material_change": material_change,
        },
    )
    return prd_version


def request_approval_for_current_prd(
    db: Session,
    *,
    case: Case,
    req: ProductRequirement,
    requested_by_identity: str,
    required_role: str = "product_manager",
) -> Approval:
    if not req.current_version_id:
        raise AppError(
            message="Cannot request approval before generating a PRD version",
            code="NO_PRD_VERSION",
            status_code=400,
        )
    prd = db.query(PRDVersion).filter(PRDVersion.id == req.current_version_id).one()

    unresolved_material = (
        db.query(RequirementConflict)
        .filter(
            RequirementConflict.requirement_id == req.id,
            RequirementConflict.resolution_status == "unresolved",
            RequirementConflict.severity == "material",
        )
        .count()
    )
    if unresolved_material > 0:
        raise AppError(
            message=(
                f"Cannot request final PRD approval while {unresolved_material} material "
                "requirement conflict(s) remain unresolved."
            ),
            code="UNRESOLVED_REQUIREMENT_CONFLICT",
            status_code=409,
        )

    if prd.has_unresolved_material_gaps:
        raise AppError(
            message="Cannot submit PRD for final approval while unresolved material requirement gaps exist.",
            code="UNRESOLVED_MATERIAL_GAPS",
            status_code=409,
        )

    existing_pending = (
        db.query(Approval)
        .filter(Approval.prd_version_id == prd.id, Approval.status == "pending")
        .one_or_none()
    )
    if existing_pending is not None:
        return existing_pending

    appr = Approval(
        requirement_id=req.id,
        prd_version_id=prd.id,
        case_id=case.id,
        required_role=required_role,
        status="pending",
        requested_by_identity=requested_by_identity,
    )
    db.add(appr)
    prd.approval_status = "awaiting_approval"
    req.status = "awaiting_approval"
    validated = validate_transition(
        case.status, CaseStatus.AWAITING_STAKEHOLDER_APPROVAL.value, initiated_by_llm=True
    )
    case.status = validated.value
    db.flush()

    _record_audit(
        db,
        action="prd.approval_requested",
        entity_type="approval",
        entity_id=appr.id,
        details={"case_id": case.id, "prd_version_id": prd.id, "version": prd.version_number},
    )
    return appr


def decide_prd_approval(
    db: Session,
    *,
    case: Case,
    req: ProductRequirement,
    prd_version_id: str,
    decision: str,
    comments: str,
    actor: ActorContext,
    expected_requirement_version: int | None = None,
) -> Approval:
    if "cases:approve_prd" not in actor.permissions:
        raise AppError(
            message=f"Role '{actor.role}' is not authorized to approve or reject PRDs",
            code="FORBIDDEN",
            status_code=403,
        )
    if expected_requirement_version is not None and req.version != expected_requirement_version:
        raise AppError(
            message=(
                f"Stale requirement version: expected v{expected_requirement_version}, "
                f"current is v{req.version}"
            ),
            code="STALE_REQUIREMENT_VERSION",
            status_code=409,
        )

    prd = (
        db.query(PRDVersion)
        .filter(PRDVersion.id == prd_version_id, PRDVersion.requirement_id == req.id)
        .one_or_none()
    )
    if prd is None:
        raise AppError(
            message=f"PRD version '{prd_version_id}' not found on requirement '{req.id}'",
            code="PRD_VERSION_NOT_FOUND",
            status_code=404,
        )
    if prd.id != req.current_version_id or prd.approval_status == "superseded":
        raise AppError(
            message=(
                f"Cannot approve or decide stale PRD v{prd.version_number}; "
                f"current version is v{req.current_version_number}."
            ),
            code="STALE_PRD_VERSION",
            status_code=409,
        )

    if decision == "approved":
        unresolved_material = (
            db.query(RequirementConflict)
            .filter(
                RequirementConflict.requirement_id == req.id,
                RequirementConflict.resolution_status == "unresolved",
                RequirementConflict.severity == "material",
            )
            .count()
        )
        if unresolved_material > 0:
            raise AppError(
                message="PRD approval is blocked while unresolved material requirement conflicts exist.",
                code="UNRESOLVED_REQUIREMENT_CONFLICT",
                status_code=409,
            )
        if prd.has_unresolved_material_gaps:
            raise AppError(
                message="PRD approval is blocked while unresolved material requirement gaps remain open.",
                code="UNRESOLVED_MATERIAL_GAPS",
                status_code=409,
            )

    appr = (
        db.query(Approval)
        .filter(Approval.prd_version_id == prd.id, Approval.status == "pending")
        .order_by(Approval.created_at.desc())
        .first()
    )
    if appr is None:
        appr = Approval(
            requirement_id=req.id,
            prd_version_id=prd.id,
            case_id=case.id,
            required_role="product_manager",
            requested_by_identity=actor.identity,
        )
        db.add(appr)

    appr.status = decision
    appr.decision_comments = comments.strip()
    appr.approver_identity = actor.identity
    appr.decided_at = utc_now()

    prd.approval_status = decision
    req.version += 1

    if decision == "approved":
        req.status = "approved"
        case.status = validate_transition(
            case.status, CaseStatus.PRD_APPROVED.value, initiated_by_llm=False
        ).value
    elif decision == "changes_requested":
        req.status = "changes_requested"
        case.status = validate_transition(
            case.status, CaseStatus.CHANGES_REQUESTED.value, initiated_by_llm=False
        ).value
    else:  # rejected
        req.status = "rejected"
        case.status = validate_transition(
            case.status, CaseStatus.PRD_DRAFTED.value, initiated_by_llm=False
        ).value

    db.flush()
    _record_audit(
        db,
        action=f"prd.approval_{decision}",
        entity_type="approval",
        entity_id=appr.id,
        details={
            "case_id": case.id,
            "prd_version_id": prd.id,
            "version_number": prd.version_number,
            "approver": actor.identity,
        },
    )
    return appr


def resolve_requirement_conflict(
    db: Session,
    *,
    case: Case,
    req: ProductRequirement,
    conflict_id: str,
    approved_resolution: str,
    actor: ActorContext,
    supersede_existing_decision: bool = True,
    resolution_notes: str | None = None,
) -> tuple[RequirementConflict, RequirementDecision]:
    if "cases:resolve_conflict" not in actor.permissions:
        raise AppError(
            message=f"Role '{actor.role}' is not authorized to resolve requirement conflicts",
            code="FORBIDDEN",
            status_code=403,
        )

    conflict = (
        db.query(RequirementConflict)
        .filter(
            RequirementConflict.id == conflict_id,
            RequirementConflict.requirement_id == req.id,
        )
        .one_or_none()
    )
    if conflict is None:
        raise AppError(
            message=f"Conflict '{conflict_id}' not found on requirement '{req.id}'",
            code="CONFLICT_NOT_FOUND",
            status_code=404,
        )
    if conflict.resolution_status == "resolved":
        raise AppError(
            message="This requirement conflict is already resolved.",
            code="CONFLICT_ALREADY_RESOLVED",
            status_code=409,
        )

    new_dec = RequirementDecision(
        requirement_id=req.id,
        case_id=case.id,
        prd_version_id=req.current_version_id,
        statement=approved_resolution.strip(),
        category="conflict_resolution",
        stakeholder_identity=actor.identity,
        supporting_evidence_ids_json="[]",
        status="agreed",
    )
    db.add(new_dec)
    db.flush()

    if supersede_existing_decision and conflict.existing_decision_id:
        old_dec = (
            db.query(RequirementDecision)
            .filter(RequirementDecision.id == conflict.existing_decision_id)
            .one_or_none()
        )
        if old_dec is not None:
            old_dec.status = "superseded"
            old_dec.superseded_by_decision_id = new_dec.id

    conflict.resolution_status = "resolved"
    conflict.approved_resolution = (
        f"{approved_resolution.strip()}"
        + (f" ({resolution_notes.strip()})" if resolution_notes and resolution_notes.strip() else "")
    )
    conflict.resolution_author_identity = actor.identity
    conflict.resolved_at = utc_now()

    remaining_unresolved = (
        db.query(RequirementConflict)
        .filter(
            RequirementConflict.requirement_id == req.id,
            RequirementConflict.id != conflict.id,
            RequirementConflict.resolution_status == "unresolved",
            RequirementConflict.severity == "material",
        )
        .count()
    )
    req.version += 1
    if remaining_unresolved == 0:
        req.status = "changes_requested"
        if case.status != CaseStatus.CHANGES_REQUESTED.value:
            case.status = validate_transition(
                case.status, CaseStatus.CHANGES_REQUESTED.value, initiated_by_llm=False
            ).value

    db.flush()
    _record_audit(
        db,
        action="prd.conflict_resolved",
        entity_type="requirement_conflict",
        entity_id=conflict.id,
        details={
            "case_id": case.id,
            "resolver": actor.identity,
            "new_decision_id": new_dec.id,
            "superseded_decision_id": conflict.existing_decision_id if supersede_existing_decision else None,
        },
    )
    return conflict, new_dec


def generate_tickets_for_approved_prd(
    db: Session,
    *,
    case: Case,
    req: ProductRequirement,
    prd_version_id: str,
    items: list[GenerateTicketsItemInput],
    actor_identity: str,
) -> tuple[list[EngineeringTicket], int]:
    """
    Create idempotent EngineeringTicket rows strictly from the current approved,
    conflict-free PRDVersion. Returns `(tickets_for_version, created_count)`.
    """
    prd = (
        db.query(PRDVersion)
        .filter(PRDVersion.id == prd_version_id, PRDVersion.requirement_id == req.id)
        .one_or_none()
    )
    if prd is None:
        raise AppError(
            message=f"PRD version '{prd_version_id}' not found",
            code="PRD_VERSION_NOT_FOUND",
            status_code=404,
        )
    if prd.id != req.current_version_id or prd.approval_status == "superseded":
        raise AppError(
            message=f"Cannot generate tickets from stale PRD v{prd.version_number}",
            code="STALE_PRD_VERSION",
            status_code=409,
        )
    if prd.approval_status != "approved":
        raise AppError(
            message=(
                f"Cannot generate engineering tickets before human approval "
                f"(current PRD status: '{prd.approval_status}')"
            ),
            code="PRD_APPROVAL_REQUIRED",
            status_code=403,
        )

    unresolved_material = (
        db.query(RequirementConflict)
        .filter(
            RequirementConflict.requirement_id == req.id,
            RequirementConflict.resolution_status == "unresolved",
            RequirementConflict.severity == "material",
        )
        .count()
    )
    if unresolved_material > 0:
        raise AppError(
            message="Cannot generate tickets while material requirement conflicts remain unresolved",
            code="UNRESOLVED_REQUIREMENT_CONFLICT",
            status_code=409,
        )

    existing_count = (
        db.query(EngineeringTicket)
        .filter(EngineeringTicket.case_id == case.id)
        .count()
    )
    seq = existing_count
    created_count = 0

    for item in items:
        norm_title = " ".join(item.title.strip().lower().split())
        idem_hash = hashlib.sha256(f"{prd.id}|{norm_title}".encode("utf-8")).hexdigest()
        already = (
            db.query(EngineeringTicket)
            .filter(
                EngineeringTicket.prd_version_id == prd.id,
                EngineeringTicket.idempotency_hash == idem_hash,
            )
            .one_or_none()
        )
        if already is not None:
            continue
        seq += 1
        ticket = EngineeringTicket(
            case_id=case.id,
            requirement_id=req.id,
            prd_version_id=prd.id,
            ticket_key=f"ENG-{case.reference_code}-{seq:02d}",
            idempotency_hash=idem_hash,
            title=item.title.strip()[:255],
            description=item.description.strip(),
            scope=item.scope.strip(),
            acceptance_criteria_json=json.dumps(item.acceptance_criteria),
            dependencies_json=json.dumps(item.dependencies),
            edge_cases_json=json.dumps(item.edge_cases),
            priority=item.priority,
            assigned_role="unassigned_engineering_queue",
            status="open",
        )
        db.add(ticket)
        db.flush()
        db.add(
            TicketStatusHistory(
                ticket_id=ticket.id,
                case_id=case.id,
                previous_status="none",
                new_status="open",
                actor_identity=actor_identity,
                reason=f"Generated from approved PRD v{prd.version_number}",
            )
        )
        created_count += 1

    db.flush()
    if created_count > 0:
        req.status = "tickets_created"
        if case.status != CaseStatus.TICKETS_CREATED.value:
            case.status = validate_transition(
                case.status, CaseStatus.TICKETS_CREATED.value, initiated_by_llm=False
            ).value
        _record_audit(
            db,
            action="prd.tickets_generated",
            entity_type="prd_version",
            entity_id=prd.id,
            details={
                "case_id": case.id,
                "prd_version_id": prd.id,
                "created_count": created_count,
                "actor": actor_identity,
            },
        )

    all_for_version = (
        db.query(EngineeringTicket)
        .filter(EngineeringTicket.prd_version_id == prd.id)
        .order_by(EngineeringTicket.ticket_key.asc())
        .all()
    )
    return all_for_version, created_count


# --- DTO Mappers ---


def to_prd_version_dto(row: PRDVersion) -> PRDVersionDTO:
    return PRDVersionDTO(
        id=row.id,
        requirement_id=row.requirement_id,
        case_id=row.case_id,
        version_number=row.version_number,
        previous_version_id=row.previous_version_id,
        content=StructuredPRDSchema.model_validate_json(row.content_json),
        change_summary=row.change_summary,
        author_identity=row.author_identity,
        supporting_evidence_ids=_load_json_list(row.supporting_evidence_ids_json),
        approval_status=row.approval_status,
        has_unresolved_material_gaps=row.has_unresolved_material_gaps,
        created_at=row.created_at,
    )


def to_decision_dto(row: RequirementDecision) -> RequirementDecisionDTO:
    return RequirementDecisionDTO(
        id=row.id,
        requirement_id=row.requirement_id,
        case_id=row.case_id,
        prd_version_id=row.prd_version_id,
        statement=row.statement,
        category=row.category,
        stakeholder_identity=row.stakeholder_identity,
        source_message_id=row.source_message_id,
        supporting_evidence_ids=_load_json_list(row.supporting_evidence_ids_json),
        status=row.status,
        superseded_by_decision_id=row.superseded_by_decision_id,
        created_at=row.created_at,
    )


def to_conflict_dto(row: RequirementConflict) -> RequirementConflictDTO:
    return RequirementConflictDTO(
        id=row.id,
        requirement_id=row.requirement_id,
        prd_version_id=row.prd_version_id,
        case_id=row.case_id,
        existing_decision_id=row.existing_decision_id,
        existing_statement=row.existing_statement,
        conflicting_statement=row.conflicting_statement,
        stakeholder_a_identity=row.stakeholder_a_identity,
        stakeholder_b_identity=row.stakeholder_b_identity,
        source_message_a_id=row.source_message_a_id,
        source_message_b_id=row.source_message_b_id,
        explanation=row.explanation,
        business_implications=row.business_implications,
        technical_implications=row.technical_implications,
        resolution_options=_load_json_list(row.resolution_options_json),
        severity=row.severity,
        resolution_status=row.resolution_status,
        approved_resolution=row.approved_resolution,
        resolution_author_identity=row.resolution_author_identity,
        resolved_at=row.resolved_at,
        created_at=row.created_at,
    )


def to_approval_dto(row: Approval) -> ApprovalDTO:
    return ApprovalDTO(
        id=row.id,
        requirement_id=row.requirement_id,
        prd_version_id=row.prd_version_id,
        case_id=row.case_id,
        required_role=row.required_role,
        status=row.status,
        decision_comments=row.decision_comments,
        requested_by_identity=row.requested_by_identity,
        approver_identity=row.approver_identity,
        decided_at=row.decided_at,
        created_at=row.created_at,
    )


def to_ticket_dto(row: EngineeringTicket) -> EngineeringTicketDTO:
    progress_items: list[TicketProgressNoteDTO] = []
    raw_notes = getattr(row, "progress_notes_json", None)
    if raw_notes:
        try:
            parsed = json.loads(raw_notes)
            if isinstance(parsed, list):
                for item in parsed:
                    if isinstance(item, dict) and item.get("note"):
                        progress_items.append(
                            TicketProgressNoteDTO(
                                author_identity=str(item.get("author_identity") or "system"),
                                note=str(item.get("note")),
                                created_at=str(item.get("created_at") or ""),
                            )
                        )
        except json.JSONDecodeError:
            pass
    return EngineeringTicketDTO(
        id=row.id,
        case_id=row.case_id,
        requirement_id=row.requirement_id,
        prd_version_id=row.prd_version_id,
        ticket_key=row.ticket_key,
        title=row.title,
        description=row.description,
        scope=row.scope,
        acceptance_criteria=_load_json_list(row.acceptance_criteria_json),
        dependencies=_load_json_list(row.dependencies_json),
        edge_cases=_load_json_list(row.edge_cases_json),
        priority=row.priority,
        assigned_role=row.assigned_role,
        status=row.status,
        blocker_info=row.blocker_info,
        owner_identity=getattr(row, "owner_identity", None),
        assignee_id=getattr(row, "assignee_id", None),
        due_at=getattr(row, "due_at", None),
        blocked_by_ticket_ids=_load_json_list(getattr(row, "blocked_by_ticket_ids_json", None)),
        progress_notes=progress_items,
        completion_evidence=getattr(row, "completion_evidence", None),
        investigation_id=getattr(row, "investigation_id", None),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_product_requirement_detail_dto(
    db: Session, case_id: str
) -> ProductRequirementDetailDTO | None:
    req = (
        db.query(ProductRequirement)
        .filter(ProductRequirement.case_id == case_id)
        .one_or_none()
    )
    if req is None:
        return None
    versions = (
        db.query(PRDVersion)
        .filter(PRDVersion.requirement_id == req.id)
        .order_by(PRDVersion.version_number.desc())
        .all()
    )
    decisions = (
        db.query(RequirementDecision)
        .filter(RequirementDecision.requirement_id == req.id)
        .order_by(RequirementDecision.created_at.asc())
        .all()
    )
    conflicts = (
        db.query(RequirementConflict)
        .filter(RequirementConflict.requirement_id == req.id)
        .order_by(RequirementConflict.created_at.desc())
        .all()
    )
    approvals = (
        db.query(Approval)
        .filter(Approval.requirement_id == req.id)
        .order_by(Approval.created_at.desc())
        .all()
    )
    tickets = (
        db.query(EngineeringTicket)
        .filter(EngineeringTicket.requirement_id == req.id)
        .order_by(EngineeringTicket.ticket_key.asc())
        .all()
    )
    return ProductRequirementDetailDTO(
        id=req.id,
        case_id=req.case_id,
        title=req.title,
        business_objective=req.business_objective,
        current_version_number=req.current_version_number,
        current_version_id=req.current_version_id,
        owner_identity=req.owner_identity,
        stakeholder_identities=_load_json_list(req.stakeholder_identities_json),
        status=req.status,
        version=req.version,
        created_at=req.created_at,
        updated_at=req.updated_at,
        prd_versions=[to_prd_version_dto(v) for v in versions],
        decisions=[to_decision_dto(d) for d in decisions],
        conflicts=[to_conflict_dto(c) for c in conflicts],
        approvals=[to_approval_dto(a) for a in approvals],
        tickets=[to_ticket_dto(t) for t in tickets],
    )


def list_product_requirements(db: Session) -> list[ProductRequirementListItemDTO]:
    rows = (
        db.query(ProductRequirement, Case)
        .join(Case, ProductRequirement.case_id == Case.id)
        .order_by(ProductRequirement.updated_at.desc())
        .all()
    )
    items: list[ProductRequirementListItemDTO] = []
    for req, case in rows:
        latest_approval_status: str | None = None
        if req.current_version_id:
            pv = (
                db.query(PRDVersion)
                .filter(PRDVersion.id == req.current_version_id)
                .one_or_none()
            )
            if pv is not None:
                latest_approval_status = pv.approval_status
        unresolved = (
            db.query(RequirementConflict)
            .filter(
                RequirementConflict.requirement_id == req.id,
                RequirementConflict.resolution_status == "unresolved",
            )
            .count()
        )
        tickets_count = (
            db.query(EngineeringTicket)
            .filter(EngineeringTicket.requirement_id == req.id)
            .count()
        )
        items.append(
            ProductRequirementListItemDTO(
                id=req.id,
                case_id=req.case_id,
                case_reference_code=case.reference_code,
                title=req.title,
                business_objective=req.business_objective,
                current_version_number=req.current_version_number,
                current_version_id=req.current_version_id,
                latest_approval_status=latest_approval_status,
                unresolved_conflicts_count=unresolved,
                tickets_count=tickets_count,
                status=req.status,
                updated_at=req.updated_at,
            )
        )
    return items
