"""Phase 2 persistent database models for sandbox workspaces, investigations, patches, tests, reviews, and escalations."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utc_now
from app.models.foundation import _uuid_str


class EngineeringWorkspace(TimestampMixin, Base):
    """Isolated per-case engineering workspace copied from baseline sandbox."""

    __tablename__ = "engineering_workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    workspace_path: Mapped[str] = mapped_column(String(500), nullable=False)
    baseline_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    current_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="active", nullable=False)
    git_branch: Mapped[str | None] = mapped_column(String(120), nullable=True)
    fault_injection_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class EngineeringInvestigation(TimestampMixin, Base):
    """Persistent autonomous engineering investigation record."""

    __tablename__ = "engineering_investigations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("engineering_workspaces.id", ondelete="SET NULL"), nullable=True
    )
    expected_behaviour: Mapped[str | None] = mapped_column(Text, nullable=True)
    actual_behaviour: Mapped[str | None] = mapped_column(Text, nullable=True)
    reproduction_status: Mapped[str] = mapped_column(
        String(40), default="not_attempted", nullable=False
    )
    investigation_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    root_cause_hypothesis: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_evidence_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="investigating", nullable=False)
    patch_attempts_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    patch_attempts: Mapped[list["PatchAttempt"]] = relationship(
        "PatchAttempt",
        back_populates="investigation",
        cascade="all, delete-orphan",
        order_by="PatchAttempt.attempt_number",
    )
    test_executions: Mapped[list["TestExecution"]] = relationship(
        "TestExecution",
        back_populates="investigation",
        cascade="all, delete-orphan",
        order_by="TestExecution.created_at",
    )
    reviews: Mapped[list["EngineeringReview"]] = relationship(
        "EngineeringReview",
        back_populates="investigation",
        cascade="all, delete-orphan",
        order_by="EngineeringReview.created_at",
    )
    escalations: Mapped[list["EscalationRecord"]] = relationship(
        "EscalationRecord",
        back_populates="investigation",
        cascade="all, delete-orphan",
        order_by="EscalationRecord.created_at",
    )


class PatchAttempt(TimestampMixin, Base):
    """Candidate sandbox patch proposal, validation, application, and rollback tracking."""

    __tablename__ = "patch_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    investigation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("engineering_investigations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    baseline_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    proposed_diff: Mapped[str] = mapped_column(Text, nullable=False)
    patch_signature: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    expected_impact: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_evidence_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    affected_files_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    validation_status: Mapped[str] = mapped_column(String(40), default="pending", nullable=False)
    validation_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    application_status: Mapped[str] = mapped_column(
        String(40), default="not_applied", nullable=False
    )
    rollback_status: Mapped[str] = mapped_column(
        String(40), default="not_needed", nullable=False
    )
    pre_patch_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    post_rollback_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    investigation: Mapped["EngineeringInvestigation"] = relationship(
        "EngineeringInvestigation", back_populates="patch_attempts"
    )


class TestExecution(Base):
    """Real pytest execution output captured against baseline or candidate workspace."""

    __tablename__ = "test_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    investigation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("engineering_investigations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patch_attempt_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("patch_attempts.id", ondelete="SET NULL"), nullable=True
    )
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    command_identifier: Mapped[str] = mapped_column(String(120), nullable=False)
    exit_code: Mapped[int] = mapped_column(Integer, nullable=False)
    stdout: Mapped[str] = mapped_column(Text, nullable=False)
    stderr: Mapped[str] = mapped_column(Text, nullable=False)
    passed_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failed_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    skipped_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    timed_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    execution_environment: Mapped[str] = mapped_column(String(64), nullable=False)
    fault_injection_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    investigation: Mapped["EngineeringInvestigation"] = relationship(
        "EngineeringInvestigation", back_populates="test_executions"
    )


class EngineeringReview(TimestampMixin, Base):
    """Human engineering approval gate, local Git branch/commit, and GitHub PR tracking."""

    __tablename__ = "engineering_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    investigation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("engineering_investigations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patch_attempt_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patch_attempts.id", ondelete="CASCADE"), nullable=False
    )
    approval_status: Mapped[str] = mapped_column(String(40), default="pending", nullable=False)
    approver_identity: Mapped[str | None] = mapped_column(String(150), nullable=True)
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    git_branch: Mapped[str | None] = mapped_column(String(120), nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    git_diff: Mapped[str | None] = mapped_column(Text, nullable=True)
    pr_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    integration_status: Mapped[str] = mapped_column(
        String(50), default="review_pending", nullable=False
    )
    failure_details: Mapped[str | None] = mapped_column(Text, nullable=True)

    investigation: Mapped["EngineeringInvestigation"] = relationship(
        "EngineeringInvestigation", back_populates="reviews"
    )


class EscalationRecord(TimestampMixin, Base):
    """Complete engineering escalation record when autonomous resolution fails or is blocked."""

    __tablename__ = "escalations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    investigation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("engineering_investigations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    business_impact: Mapped[str] = mapped_column(Text, nullable=False)
    reproduction_steps: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    attempted_patch_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    test_failure_summary: Mapped[str] = mapped_column(Text, nullable=False)
    remaining_uncertainties: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_actions: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="open", nullable=False)

    investigation: Mapped["EngineeringInvestigation"] = relationship(
        "EngineeringInvestigation", back_populates="escalations"
    )
