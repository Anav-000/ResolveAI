"""Phase 4 immutable knowledge versioning, contradiction handling, and continuous learning."""

import json
import re
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.identity import ActorContext
from app.core.logging import request_id_ctx
from app.models import AuditEvent, KnowledgeRecord, KnowledgeVersion
from app.models.base import utc_now
from app.models.enums import KnowledgeStatus
from app.schemas.cases import KnowledgeRecordDTO
from app.schemas.governance import KnowledgeDetailDTO, KnowledgeVersionDTO


def _slugify(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower().strip()).strip("-")
    return (base or "knowledge-entry")[:96]


def _load_tags(raw: str | None) -> list[str]:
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
    actor: ActorContext,
    previous_state: str | None = None,
    new_state: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditEvent(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_identity=actor.identity,
            previous_state=previous_state,
            new_state=new_state,
            details_json=json.dumps(details or {}, default=str),
            request_id=request_id_ctx.get(),
        )
    )


def to_knowledge_record_dto(row: KnowledgeRecord) -> KnowledgeRecordDTO:
    return KnowledgeRecordDTO(
        id=row.id,
        slug=row.slug,
        title=row.title,
        category=row.category,
        content=row.content,
        source_provenance=row.source_provenance,
        is_sample_sandbox=row.is_sample_sandbox,
        version=row.version,
        status=row.status,
        current_version_id=row.current_version_id,
        verification_status=row.verification_status,
        conflict_notes=row.conflict_notes,
        approved_by_identity=row.approved_by_identity,
        tags=_load_tags(row.tags_json),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_knowledge_version_dto(row: KnowledgeVersion) -> KnowledgeVersionDTO:
    return KnowledgeVersionDTO(
        id=row.id,
        knowledge_record_id=row.knowledge_record_id,
        version_number=row.version_number,
        content=row.content,
        source_provenance=row.source_provenance,
        author_identity=row.author_identity,
        effective_date=row.effective_date,
        verification_status=row.verification_status,
        previous_version_id=row.previous_version_id,
        status=row.status,
        change_reason=row.change_reason,
        created_at=row.created_at,
    )


def get_knowledge_or_404(db: Session, knowledge_id: str) -> KnowledgeRecord:
    rec = (
        db.query(KnowledgeRecord)
        .filter(
            (KnowledgeRecord.id == knowledge_id) | (KnowledgeRecord.slug == knowledge_id)
        )
        .one_or_none()
    )
    if rec is None:
        raise NotFoundError(message=f"Knowledge record '{knowledge_id}' not found")
    return rec


def get_knowledge_detail(db: Session, knowledge_id: str) -> KnowledgeDetailDTO:
    rec = get_knowledge_or_404(db, knowledge_id)
    versions = (
        db.query(KnowledgeVersion)
        .filter(KnowledgeVersion.knowledge_record_id == rec.id)
        .order_by(KnowledgeVersion.version_number.desc())
        .all()
    )
    return KnowledgeDetailDTO(
        record=to_knowledge_record_dto(rec),
        versions=[to_knowledge_version_dto(v) for v in versions],
    )


def create_knowledge_record(
    db: Session,
    *,
    title: str,
    category: str,
    content: str,
    source_provenance: str,
    tags: list[str],
    is_sample_sandbox: bool,
    actor: ActorContext,
    initial_status: str | None = None,
) -> KnowledgeRecord:
    """Create a new knowledge record with immutable v1 KnowledgeVersion."""
    slug_base = _slugify(title)
    slug = slug_base
    suffix = 1
    while db.query(KnowledgeRecord).filter(KnowledgeRecord.slug == slug).first() is not None:
        suffix += 1
        slug = f"{slug_base[:88]}-{suffix}"

    can_approve = "knowledge:approve" in actor.permissions
    status_val = initial_status or (
        KnowledgeStatus.ACTIVE.value if can_approve else KnowledgeStatus.PROPOSED.value
    )
    verif = "verified" if status_val == KnowledgeStatus.ACTIVE.value else "pending_review"

    rec = KnowledgeRecord(
        slug=slug,
        title=title.strip(),
        category=category.strip(),
        content=content.strip(),
        source_provenance=source_provenance.strip(),
        is_sample_sandbox=is_sample_sandbox,
        version=1,
        status=status_val,
        verification_status=verif,
        approved_by_identity=actor.identity if status_val == KnowledgeStatus.ACTIVE.value else None,
        tags_json=json.dumps([t.strip().lower() for t in tags if t.strip()]),
    )
    db.add(rec)
    db.flush()

    ver = KnowledgeVersion(
        knowledge_record_id=rec.id,
        version_number=1,
        content=rec.content,
        source_provenance=rec.source_provenance,
        author_identity=actor.identity,
        effective_date=utc_now(),
        verification_status=verif,
        previous_version_id=None,
        status=status_val,
        change_reason="Initial knowledge version",
    )
    db.add(ver)
    db.flush()
    rec.current_version_id = ver.id

    _record_audit(
        db,
        action="knowledge.created",
        entity_type="knowledge_record",
        entity_id=rec.id,
        actor=actor,
        new_state=status_val,
        details={"slug": rec.slug, "category": rec.category, "version": 1},
    )
    return rec


def propose_knowledge_version(
    db: Session,
    *,
    knowledge_id: str,
    content: str,
    source_provenance: str,
    change_reason: str,
    actor: ActorContext,
    auto_activate_if_authorized: bool = False,
) -> KnowledgeVersion:
    """
    Create a new immutable KnowledgeVersion without overwriting previous versions.
    Authoritative updates remain in `proposed` status unless explicitly activated by an approver.
    """
    rec = get_knowledge_or_404(db, knowledge_id)
    prev_ver_num = (
        db.query(KnowledgeVersion.version_number)
        .filter(KnowledgeVersion.knowledge_record_id == rec.id)
        .order_by(KnowledgeVersion.version_number.desc())
        .limit(1)
        .scalar()
        or rec.version
        or 0
    )
    next_num = int(prev_ver_num) + 1
    can_activate = auto_activate_if_authorized and ("knowledge:approve" in actor.permissions)

    if can_activate:
        # Supersede prior active versions cleanly without deleting or mutating content
        prior_active = (
            db.query(KnowledgeVersion)
            .filter(
                KnowledgeVersion.knowledge_record_id == rec.id,
                KnowledgeVersion.status == KnowledgeStatus.ACTIVE.value,
            )
            .all()
        )
        for pv in prior_active:
            pv.status = KnowledgeStatus.SUPERSEDED.value
        new_status = KnowledgeStatus.ACTIVE.value
        verif = "verified"
    else:
        new_status = KnowledgeStatus.PROPOSED.value
        verif = "pending_review"

    ver = KnowledgeVersion(
        knowledge_record_id=rec.id,
        version_number=next_num,
        content=content.strip(),
        source_provenance=source_provenance.strip(),
        author_identity=actor.identity,
        effective_date=utc_now(),
        verification_status=verif,
        previous_version_id=rec.current_version_id,
        status=new_status,
        change_reason=change_reason.strip(),
    )
    db.add(ver)
    db.flush()

    if can_activate:
        prev_state = rec.status
        rec.current_version_id = ver.id
        rec.version = next_num
        rec.content = ver.content
        rec.source_provenance = ver.source_provenance
        rec.status = KnowledgeStatus.ACTIVE.value
        rec.verification_status = "verified"
        rec.approved_by_identity = actor.identity
        _record_audit(
            db,
            action="knowledge.version_activated",
            entity_type="knowledge_record",
            entity_id=rec.id,
            actor=actor,
            previous_state=prev_state,
            new_state=rec.status,
            details={"version_number": next_num, "change_reason": change_reason},
        )
    else:
        _record_audit(
            db,
            action="knowledge.version_proposed",
            entity_type="knowledge_record",
            entity_id=rec.id,
            actor=actor,
            previous_state=rec.status,
            new_state="proposed_version_pending",
            details={"version_number": next_num, "change_reason": change_reason},
        )
    return ver


def flag_knowledge_contradiction(
    db: Session,
    *,
    knowledge_id: str,
    conflict_notes: str,
    actor: ActorContext,
    conflicting_source: str | None = None,
) -> KnowledgeRecord:
    """Flag a knowledge entry as disputed while preserving existing active/historical versions."""
    rec = get_knowledge_or_404(db, knowledge_id)
    prev_status = rec.status
    note = conflict_notes.strip()
    if conflicting_source and conflicting_source.strip():
        note = f"[{conflicting_source.strip()}] {note}"
    rec.status = KnowledgeStatus.DISPUTED.value
    rec.verification_status = "disputed"
    rec.conflict_notes = note
    if rec.current_version_id:
        cur = (
            db.query(KnowledgeVersion)
            .filter(KnowledgeVersion.id == rec.current_version_id)
            .one_or_none()
        )
        if cur is not None:
            cur.status = KnowledgeStatus.DISPUTED.value
            cur.verification_status = "disputed"

    _record_audit(
        db,
        action="knowledge.contradiction_flagged",
        entity_type="knowledge_record",
        entity_id=rec.id,
        actor=actor,
        previous_state=prev_status,
        new_state=rec.status,
        details={"conflict_notes": note},
    )
    return rec


def resolve_knowledge_contradiction(
    db: Session,
    *,
    knowledge_id: str,
    decision: str,
    resolution_notes: str,
    actor: ActorContext,
    replacement_content: str | None = None,
    source_provenance: str | None = None,
) -> KnowledgeRecord:
    """Authorised human resolution of disputed or proposed knowledge."""
    if "knowledge:approve" not in actor.permissions:
        raise AppError(
            message=f"Role '{actor.role}' is not authorized to resolve or approve knowledge.",
            code="FORBIDDEN",
            status_code=403,
        )
    rec = get_knowledge_or_404(db, knowledge_id)
    prev_status = rec.status

    if decision == "mark_outdated":
        rec.status = KnowledgeStatus.OUTDATED.value
        rec.verification_status = "outdated"
        rec.conflict_notes = f"Marked outdated by {actor.identity}: {resolution_notes.strip()}"
        if rec.current_version_id:
            cur = (
                db.query(KnowledgeVersion)
                .filter(KnowledgeVersion.id == rec.current_version_id)
                .one_or_none()
            )
            if cur is not None:
                cur.status = KnowledgeStatus.OUTDATED.value
                cur.verification_status = "outdated"
    elif decision == "replace_content":
        if not replacement_content or len(replacement_content.strip()) < 10:
            raise AppError(
                message="replacement_content (at least 10 chars) is required for replace_content",
                code="INVALID_KNOWLEDGE_RESOLUTION",
                status_code=422,
            )
        propose_knowledge_version(
            db,
            knowledge_id=rec.id,
            content=replacement_content,
            source_provenance=(source_provenance or rec.source_provenance),
            change_reason=f"Conflict resolution: {resolution_notes.strip()}",
            actor=actor,
            auto_activate_if_authorized=True,
        )
        rec.conflict_notes = f"Resolved via new version by {actor.identity}: {resolution_notes.strip()}"
    elif decision == "approve_current":
        rec.status = KnowledgeStatus.ACTIVE.value
        rec.verification_status = "verified"
        rec.approved_by_identity = actor.identity
        rec.conflict_notes = f"Confirmed current version by {actor.identity}: {resolution_notes.strip()}"
        if rec.current_version_id:
            cur = (
                db.query(KnowledgeVersion)
                .filter(KnowledgeVersion.id == rec.current_version_id)
                .one_or_none()
            )
            if cur is not None:
                cur.status = KnowledgeStatus.ACTIVE.value
                cur.verification_status = "verified"
    else:
        raise AppError(
            message=f"Unsupported knowledge resolution decision '{decision}'",
            code="INVALID_KNOWLEDGE_RESOLUTION",
            status_code=422,
        )

    _record_audit(
        db,
        action="knowledge.resolved",
        entity_type="knowledge_record",
        entity_id=rec.id,
        actor=actor,
        previous_state=prev_status,
        new_state=rec.status,
        details={"decision": decision, "notes": resolution_notes},
    )
    return rec


def approve_knowledge_version(
    db: Session,
    *,
    knowledge_id: str,
    version_id: str,
    actor: ActorContext,
    notes: str | None = None,
) -> KnowledgeRecord:
    """Activate a specific proposed KnowledgeVersion after authorised human review."""
    if "knowledge:approve" not in actor.permissions:
        raise AppError(
            message=f"Role '{actor.role}' is not authorized to approve knowledge versions.",
            code="FORBIDDEN",
            status_code=403,
        )
    rec = get_knowledge_or_404(db, knowledge_id)
    target = (
        db.query(KnowledgeVersion)
        .filter(
            KnowledgeVersion.id == version_id,
            KnowledgeVersion.knowledge_record_id == rec.id,
        )
        .one_or_none()
    )
    if target is None:
        raise NotFoundError(message=f"Knowledge version '{version_id}' not found")

    prev_status = rec.status
    prior_active = (
        db.query(KnowledgeVersion)
        .filter(
            KnowledgeVersion.knowledge_record_id == rec.id,
            KnowledgeVersion.id != target.id,
            KnowledgeVersion.status == KnowledgeStatus.ACTIVE.value,
        )
        .all()
    )
    for pv in prior_active:
        pv.status = KnowledgeStatus.SUPERSEDED.value

    target.status = KnowledgeStatus.ACTIVE.value
    target.verification_status = "verified"
    rec.current_version_id = target.id
    rec.version = target.version_number
    rec.content = target.content
    rec.source_provenance = target.source_provenance
    rec.status = KnowledgeStatus.ACTIVE.value
    rec.verification_status = "verified"
    rec.approved_by_identity = actor.identity
    rec.conflict_notes = notes.strip() if notes and notes.strip() else rec.conflict_notes

    _record_audit(
        db,
        action="knowledge.version_approved",
        entity_type="knowledge_record",
        entity_id=rec.id,
        actor=actor,
        previous_state=prev_status,
        new_state=rec.status,
        details={"version_id": target.id, "version_number": target.version_number},
    )
    return rec
