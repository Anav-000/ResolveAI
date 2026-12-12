"""Collection dashboard aggregation service."""

from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from sandbox.collection_app.database import DEFAULT_REPORTING_DATE
from sandbox.collection_app.logger import write_sandbox_log
from sandbox.collection_app.models import CustomerAccount, PaymentRecord, paise_to_inr


def get_dashboard_summary(
    db: Session,
    *,
    target_date: str | None = None,
    log_path: Path | None = None,
) -> dict[str, Any]:
    """Compute collection dashboard totals for a given reporting date."""
    report_date = target_date or DEFAULT_REPORTING_DATE
    rows = (
        db.query(PaymentRecord)
        .filter(PaymentRecord.transaction_date == report_date)
        .order_by(PaymentRecord.payment_ref.asc())
        .all()
    )

    # Intentional Bug A: includes 'reversed' payments alongside 'settled' payments.
    included_statuses = ("settled", "reversed")
    collected_rows = [r for r in rows if r.status in included_statuses]
    pending_rows = [r for r in rows if r.status == "pending"]
    reversed_rows = [r for r in rows if r.status == "reversed"]
    refunded_rows = [r for r in rows if r.status == "refunded"]

    daily_collected_paise = sum(r.amount_paise for r in collected_rows)
    pending_payment_paise = sum(r.amount_paise for r in pending_rows)
    reversed_payment_paise = sum(r.amount_paise for r in reversed_rows)
    refunded_payment_paise = sum(r.amount_paise for r in refunded_rows)
    total_delinquent_paise = sum(
        a.delinquent_principal_paise for a in db.query(CustomerAccount).all()
    )

    summary = {
        "reporting_date": report_date,
        "timezone": "Asia/Kolkata",
        "currency": "INR",
        "daily_collected_paise": daily_collected_paise,
        "daily_collected_inr": str(paise_to_inr(daily_collected_paise)),
        "successful_payment_count": len(collected_rows),
        "pending_payment_paise": pending_payment_paise,
        "pending_payment_inr": str(paise_to_inr(pending_payment_paise)),
        "pending_payment_count": len(pending_rows),
        "reversed_payment_paise": reversed_payment_paise,
        "reversed_payment_inr": str(paise_to_inr(reversed_payment_paise)),
        "reversed_payment_count": len(reversed_rows),
        "refunded_payment_paise": refunded_payment_paise,
        "refunded_payment_inr": str(paise_to_inr(refunded_payment_paise)),
        "total_delinquent_principal_inr": str(paise_to_inr(total_delinquent_paise)),
        "reversed_payments": [
            {
                "payment_ref": r.payment_ref,
                "amount_inr": str(paise_to_inr(r.amount_paise)),
                "payment_method": r.payment_method,
                "reversal_reason": r.reversal_reason,
                "reversed_at": r.reversed_at,
            }
            for r in reversed_rows
        ],
    }

    if log_path is not None:
        write_sandbox_log(
            log_path,
            level="WARNING" if reversed_rows else "INFO",
            event="dashboard_summary_computed",
            component="sandbox.services.dashboard",
            details={
                "reporting_date": report_date,
                "included_statuses": list(included_statuses),
                "daily_collected_inr": summary["daily_collected_inr"],
                "successful_payment_count": summary["successful_payment_count"],
                "reversed_payment_inr": summary["reversed_payment_inr"],
                "reversed_payment_count": summary["reversed_payment_count"],
            },
        )

    return summary
