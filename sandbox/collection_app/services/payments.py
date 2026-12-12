"""Read-only payment record listing service."""

from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from sandbox.collection_app.logger import write_sandbox_log
from sandbox.collection_app.models import CustomerAccount, PaymentRecord, paise_to_inr


def list_payment_records(
    db: Session,
    *,
    transaction_date: str | None = None,
    status: str | None = None,
    payment_method: str | None = None,
    log_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Query payment records with optional date, status, and method filters."""
    q = db.query(PaymentRecord, CustomerAccount).join(
        CustomerAccount, PaymentRecord.account_id == CustomerAccount.id
    )
    if transaction_date:
        q = q.filter(PaymentRecord.transaction_date == transaction_date)
    if status:
        q = q.filter(PaymentRecord.status == status)
    if payment_method:
        q = q.filter(PaymentRecord.payment_method == payment_method)

    rows = q.order_by(PaymentRecord.transaction_date.desc(), PaymentRecord.payment_ref.asc()).all()
    results = [
        {
            "payment_id": p.id,
            "payment_ref": p.payment_ref,
            "account_ref": a.account_ref,
            "customer_name": a.customer_name,
            "amount_paise": p.amount_paise,
            "amount_inr": str(paise_to_inr(p.amount_paise)),
            "status": p.status,
            "payment_method": p.payment_method,
            "transaction_date": p.transaction_date,
            "reversal_reason": p.reversal_reason,
            "reversed_at": p.reversed_at,
        }
        for p, a in rows
    ]

    if log_path is not None:
        write_sandbox_log(
            log_path,
            level="INFO",
            event="payments_queried",
            component="sandbox.services.payments",
            details={
                "transaction_date": transaction_date,
                "status": status,
                "payment_method": payment_method,
                "count": len(results),
            },
        )
    return results
