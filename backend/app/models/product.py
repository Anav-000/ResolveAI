"""Phase 3 persistent database models for product requirements, versioned PRDs, decisions, conflicts, approvals, and engineering tickets."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utc_now
from app.models.foundation import _uuid_str


class ProductRequirement(TimestampMixin, Base):
    """Top-level product requirement tracked for a case across discovery, PRD versioning, conflict resolution, and tickets."""

    __tablename__ = "product_requirements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    business_objective: Mapped[str] = mapped_column(Text, nullable=False)
    current_version_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    owner_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    stakeholder_identities_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="discovering", nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    prd_versions: Mapped[list["PRDVersion"]] = relationship(
        "PRDVersion",
        back_populates="requirement",
        cascade="all, delete-orphan",
        order_by="PRDVersion.version_number",
    )
    decisions: Mapped[list["RequirementDecision"]] = relationship(
        "RequirementDecision",
        back_populates="requirement",
        cascade="all, delete-orphan",
        order_by="RequirementDecision.created_at",
    )
    conflicts: Mapped[list["RequirementConflict"]] = relationship(
        "RequirementConflict",
        back_populates="requirement",
        cascade="all, delete-orphan",
        order_by="RequirementConflict.created_at",
    )
    approvals: Mapped[list["Approval"]] = relationship(
        "Approval",
        back_populates="requirement",
        cascade="all, delete-orphan",
        order_by="Approval.created_at",
    )
    tickets: Mapped[list["EngineeringTicket"]] = relationship(
        "EngineeringTicket",
        back_populates="requirement",
        cascade="all, delete-orphan",
        order_by="EngineeringTicket.created_at",
    )


class PRDVersion(Base):
    """Immutable versioned Product Requirements Document snapshot bound to approvals and tickets."""

    __tablename__ = "prd_versions"
    __table_args__ = (
        UniqueConstraint("requirement_id", "version_number", name="uq_prd_req_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    requirement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_version_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("prd_versions.id", ondelete="SET NULL"), nullable=True
    )
    content_json: Mapped[str] = mapped_column(Text, nullable=False)
    change_summary: Mapped[str] = mapped_column(Text, nullable=False)
    author_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    supporting_evidence_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False, index=True)
    has_unresolved_material_gaps: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    requirement: Mapped["ProductRequirement"] = relationship(
        "ProductRequirement", back_populates="prd_versions"
    )
    approvals: Mapped[list["Approval"]] = relationship(
        "Approval",
        back_populates="prd_version",
        cascade="all, delete-orphan",
        order_by="Approval.created_at",
    )
    tickets: Mapped[list["EngineeringTicket"]] = relationship(
        "EngineeringTicket", back_populates="prd_version"
    )


class RequirementDecision(Base):
    """Agreed stakeholder decision persisted with provenance and explicit supersession chain."""

    __tablename__ = "requirement_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    requirement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    prd_version_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("prd_versions.id", ondelete="SET NULL"), nullable=True
    )
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="general", nullable=False)
    stakeholder_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    source_message_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    supporting_evidence_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="agreed", nullable=False, index=True)
    superseded_by_decision_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    requirement: Mapped["ProductRequirement"] = relationship(
        "ProductRequirement", back_populates="decisions"
    )


class RequirementConflict(Base):
    """Detected contradiction between an agreed requirement and a subsequent stakeholder statement."""

    __tablename__ = "requirement_conflicts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    requirement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    prd_version_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("prd_versions.id", ondelete="SET NULL"), nullable=True
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    existing_decision_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("requirement_decisions.id", ondelete="SET NULL"), nullable=True
    )
    existing_statement: Mapped[str] = mapped_column(Text, nullable=False)
    conflicting_statement: Mapped[str] = mapped_column(Text, nullable=False)
    stakeholder_a_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    stakeholder_b_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    source_message_a_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_message_b_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    business_implications: Mapped[str] = mapped_column(Text, nullable=False)
    technical_implications: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_options_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    severity: Mapped[str] = mapped_column(String(30), default="material", nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(30), default="unresolved", nullable=False, index=True)
    approved_resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_author_identity: Mapped[str | None] = mapped_column(String(150), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    requirement: Mapped["ProductRequirement"] = relationship(
        "ProductRequirement", back_populates="conflicts"
    )


class Approval(Base):
    """Explicit human stakeholder approval record bound strictly to one immutable PRD version."""

    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    requirement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    prd_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("prd_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    required_role: Mapped[str] = mapped_column(String(60), default="product_manager", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    decision_comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    approver_identity: Mapped[str | None] = mapped_column(String(150), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    requirement: Mapped["ProductRequirement"] = relationship(
        "ProductRequirement", back_populates="approvals"
    )
    prd_version: Mapped["PRDVersion"] = relationship(
        "PRDVersion", back_populates="approvals"
    )


class EngineeringTicket(TimestampMixin, Base):
    """Actionable engineering work item generated strictly from an approved, conflict-free PRD version."""

    __tablename__ = "engineering_tickets"
    __table_args__ = (
        UniqueConstraint("prd_version_id", "idempotency_hash", name="uq_ticket_version_hash"),
        UniqueConstraint("case_id", "ticket_key", name="uq_ticket_case_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requirement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_requirements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    prd_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("prd_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ticket_key: Mapped[str] = mapped_column(String(40), nullable=False)
    idempotency_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    acceptance_criteria_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    dependencies_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    edge_cases_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    priority: Mapped[str] = mapped_column(String(30), default="medium", nullable=False)
    assigned_role: Mapped[str] = mapped_column(
        String(80), default="unassigned_engineering_queue", nullable=False
    )
    owner_identity: Mapped[str | None] = mapped_column(String(150), nullable=True)
    assignee_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    blocked_by_ticket_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    progress_notes_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    completion_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    investigation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("engineering_investigations.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(40), default="open", nullable=False, index=True)
    blocker_info: Mapped[str | None] = mapped_column(Text, nullable=True)

    requirement: Mapped["ProductRequirement"] = relationship(
        "ProductRequirement", back_populates="tickets"
    )
    prd_version: Mapped["PRDVersion"] = relationship(
        "PRDVersion", back_populates="tickets"
    )
