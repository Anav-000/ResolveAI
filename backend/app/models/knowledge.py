"""Phase 1 minimal persistent knowledge foundation model."""

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.enums import KnowledgeStatus
from app.models.foundation import _uuid_str


class KnowledgeRecord(TimestampMixin, Base):
    """Persistent knowledge item (business policy, product doc, historical case, feedback)."""

    __tablename__ = "knowledge_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_provenance: Mapped[str] = mapped_column(String(255), nullable=False)
    is_sample_sandbox: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default=KnowledgeStatus.ACTIVE.value, nullable=False, index=True
    )
    tags_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
