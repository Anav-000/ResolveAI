"""Phase 1–4 persistent knowledge foundation models with immutable version history."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utc_now
from app.models.enums import KnowledgeStatus
from app.models.foundation import _uuid_str


class KnowledgeRecord(TimestampMixin, Base):
    """Persistent knowledge item (business policy, product doc, historical resolution, feedback)."""

    __tablename__ = "knowledge_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_provenance: Mapped[str] = mapped_column(String(255), nullable=False)
    is_sample_sandbox: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    current_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default=KnowledgeStatus.ACTIVE.value, nullable=False, index=True
    )
    verification_status: Mapped[str] = mapped_column(String(30), default="verified", nullable=False)
    conflict_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by_identity: Mapped[str | None] = mapped_column(String(150), nullable=True)
    tags_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)

    versions: Mapped[list["KnowledgeVersion"]] = relationship(
        "KnowledgeVersion",
        back_populates="record",
        cascade="all, delete-orphan",
        order_by="KnowledgeVersion.version_number",
    )


class KnowledgeVersion(Base):
    """Immutable version snapshot for a KnowledgeRecord."""

    __tablename__ = "knowledge_versions"
    __table_args__ = (
        UniqueConstraint("knowledge_record_id", "version_number", name="uq_knowledge_record_ver"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    knowledge_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_provenance: Mapped[str] = mapped_column(String(255), nullable=False)
    author_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    effective_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(30), default="verified", nullable=False)
    previous_version_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("knowledge_versions.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False, index=True)
    change_reason: Mapped[str] = mapped_column(Text, default="Initial version", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    record: Mapped["KnowledgeRecord"] = relationship(
        "KnowledgeRecord", back_populates="versions"
    )


class AgentFeedback(Base):
    """Stakeholder feedback on agent responses or proposed resolutions."""

    __tablename__ = "agent_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True
    )
    author_identity: Mapped[str] = mapped_column(String(150), nullable=False)
    rating: Mapped[str] = mapped_column(String(30), nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
