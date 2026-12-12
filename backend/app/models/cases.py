"""Phase 1 persistent database models for cases, conversations, evidence, and agent runs."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utc_now
from app.models.enums import (
    AgentRunStatus,
    CaseClassification,
    CasePriority,
    CaseStatus,
)
from app.models.foundation import _uuid_str


class Case(TimestampMixin, Base):
    """Top-level business/operational case tracked through intake, investigation, and closure."""

    __tablename__ = "cases"
    __table_args__ = (
        Index("ix_cases_status_classification", "status", "current_classification"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    reference_code: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_request: Mapped[str] = mapped_column(Text, nullable=False)
    requester_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    requester_identity: Mapped[str] = mapped_column(String(150), nullable=False)

    current_classification: Mapped[str] = mapped_column(
        String(50), default=CaseClassification.UNCLASSIFIED.value, nullable=False, index=True
    )
    classification_subtype: Mapped[str | None] = mapped_column(String(80), nullable=True)
    classification_provisional: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(50), default=CaseStatus.SUBMITTED.value, nullable=False, index=True
    )
    priority: Mapped[str] = mapped_column(
        String(30), default=CasePriority.UNSET.value, nullable=False
    )
    priority_justification: Mapped[str | None] = mapped_column(Text, nullable=True)

    context_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    established_facts_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    missing_info_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    assumptions_challenged_json: Mapped[str] = mapped_column(
        Text, default="[]", nullable=False
    )
    human_review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    duplicate_of_case_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    active_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    # Phase 4 Ownership, Visibility & Resolution Validation
    visibility: Mapped[str] = mapped_column(String(30), default="team", nullable=False)
    owner_identity: Mapped[str | None] = mapped_column(String(150), nullable=True)
    resolution_status: Mapped[str] = mapped_column(String(40), default="none", nullable=False)
    resolved_by_identity: Mapped[str | None] = mapped_column(String(150), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    conversations: Mapped[list["Conversation"]] = relationship(
        "Conversation", back_populates="case", cascade="all, delete-orphan"
    )
    classification_history: Mapped[list["ClassificationHistory"]] = relationship(
        "ClassificationHistory",
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="ClassificationHistory.created_at",
    )
    evidence_items: Mapped[list["Evidence"]] = relationship(
        "Evidence",
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="Evidence.retrieved_at",
    )
    agent_runs: Mapped[list["AgentRun"]] = relationship(
        "AgentRun",
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="AgentRun.started_at",
    )
    tool_executions: Mapped[list["ToolExecutionRecord"]] = relationship(
        "ToolExecutionRecord",
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="ToolExecutionRecord.created_at",
    )


class Conversation(TimestampMixin, Base):
    """Persistent conversation thread associated with a case."""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    channel: Mapped[str] = mapped_column(String(50), default="web", nullable=False)
    created_by_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    case: Mapped["Case"] = relationship("Case", back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.sequence_number",
    )
    agent_runs: Mapped[list["AgentRun"]] = relationship(
        "AgentRun", back_populates="conversation", cascade="all, delete-orphan"
    )


class Message(Base):
    """Ordered message inside a conversation (user, assistant, tool, or system)."""

    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("conversation_id", "sequence_number", name="uq_conv_sequence"),
        Index("ix_messages_case_created", "case_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    author_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    conversation: Mapped["Conversation"] = relationship(
        "Conversation", back_populates="messages"
    )


class ClassificationHistory(Base):
    """Append-only classification audit trail preserving prior classifications and rationale."""

    __tablename__ = "classification_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_classification: Mapped[str] = mapped_column(String(50), nullable=False)
    new_classification: Mapped[str] = mapped_column(String(50), nullable=False)
    subtype: Mapped[str | None] = mapped_column(String(80), nullable=True)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence_ids_json: Mapped[str] = mapped_column(
        Text, default="[]", nullable=False
    )
    is_provisional: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    case: Mapped["Case"] = relationship("Case", back_populates="classification_history")


class Evidence(Base):
    """Verifiable evidence record distinguishing user claims from tool/policy observations."""

    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    provenance: Mapped[str] = mapped_column(String(255), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(50), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    case: Mapped["Case"] = relationship("Case", back_populates="evidence_items")


class AgentRun(Base):
    """Execution telemetry and state for a single bounded orchestrator run."""

    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(40), default=AgentRunStatus.RUNNING.value, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    iterations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tool_calls_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    stop_reason: Mapped[str | None] = mapped_column(String(100), nullable=True)

    case: Mapped["Case"] = relationship("Case", back_populates="agent_runs")
    conversation: Mapped["Conversation"] = relationship(
        "Conversation", back_populates="agent_runs"
    )
    tool_executions: Mapped[list["ToolExecutionRecord"]] = relationship(
        "ToolExecutionRecord",
        back_populates="agent_run",
        cascade="all, delete-orphan",
        order_by="ToolExecutionRecord.created_at",
    )


class ToolExecutionRecord(Base):
    """Audited trace of each typed tool invocation during an agent run."""

    __tablename__ = "tool_execution_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    agent_run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    arguments_json: Mapped[str] = mapped_column(Text, nullable=False)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    agent_run: Mapped["AgentRun"] = relationship(
        "AgentRun", back_populates="tool_executions"
    )
    case: Mapped["Case"] = relationship("Case", back_populates="tool_executions")
