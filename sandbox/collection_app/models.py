"""SQLAlchemy 2.x models for the fictional collection management sandbox."""

from decimal import Decimal
from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class SandboxBase(DeclarativeBase):
    """Isolated declarative base for sandbox tables (never mixed with ResolveAI DB)."""


def paise_to_inr(paise: int) -> Decimal:
    """Convert integer minor currency units (paise) to exact INR Decimal."""
    return (Decimal(paise) / Decimal(100)).quantize(Decimal("0.01"))


class CustomerAccount(SandboxBase):
    """Synthetic borrower/customer collection account."""

    __tablename__ = "sandbox_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_ref: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    segment: Mapped[str] = mapped_column(String(50), nullable=False)
    delinquent_principal_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)

    payments: Mapped[list["PaymentRecord"]] = relationship(
        "PaymentRecord", back_populates="account", cascade="all, delete-orphan"
    )


class PaymentRecord(SandboxBase):
    """Synthetic payment transaction with minor-unit integer accounting."""

    __tablename__ = "sandbox_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_ref: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sandbox_accounts.id", ondelete="CASCADE"), nullable=False
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    payment_method: Mapped[str] = mapped_column(String(24), nullable=False)
    transaction_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    reversal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reversed_at: Mapped[str | None] = mapped_column(String(32), nullable=True)

    account: Mapped["CustomerAccount"] = relationship("CustomerAccount", back_populates="payments")
