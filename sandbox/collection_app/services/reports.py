"""Collection report export service with role-based access control and reconciliation."""

from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from sandbox.collection_app.database import DEFAULT_REPORTING_DATE
from sandbox.collection_app.logger import write_sandbox_log
from sandbox.collection_app.models import CustomerAccount, PaymentRecord, paise_to_inr

ALLOWED_EXPORT_ROLES = frozenset({"supervisor", "operations_manager", "finance_analyst"})


def _mask_customer_name(name: str) -> str:
    parts = name.split()
    return " ".join(p[0] + "***" if len(p) > 1 else p for p in parts)


def generate_collection_report(
    db: Session,
    *,
    requester_role: str,
    target_date: str | None = None,
    include_pii: bool = False,
    log_path: Path | None = None,
) -> dict[str, Any]:
    """Generate a role-restricted collection reconciliation report."""
    role = requester_role.strip().lower()
    if role not in ALLOWED_EXPORT_ROLES:
        if log_path is not None:
            write_sandbox_log(
                log_path,
                level="WARNING",
                event="report_export_denied",
                component="sandbox.services.reports",
                details={"requester_role": role},
            )
        raise PermissionError(
            f"Role '{requester_role}' is not permitted to export collection reports"
        )

    report_date = target_date or DEFAULT_REPORTING_DATE
    rows = (
        db.query(PaymentRecord, CustomerAccount)
        .join(CustomerAccount, PaymentRecord.account_id == CustomerAccount.id)
        .filter(PaymentRecord.transaction_date == report_date)
        .order_by(PaymentRecord.payment_ref.asc())
        .all()
    )

    # Intentional Bug B (multi-constraint defect):
    # 1) Wrongly includes 'pending' in gross_settled_paise (should be 'settled' only).
    # 2) Omits subtracting refunded_paise when computing net_reconciled_paise.
    gross_settled_paise = sum(
        p.amount_paise for p, _ in rows if p.status in ("settled", "pending")
    )
    refunded_paise = sum(p.amount_paise for p, _ in rows if p.status == "refunded")
    reversed_paise = sum(p.amount_paise for p, _ in rows if p.status == "reversed")
    net_reconciled_paise = gross_settled_paise

    report_rows = [
        {
            "payment_ref": p.payment_ref,
            "account_ref": a.account_ref if include_pii else f"***-{a.account_ref[-4:]}",
            "customer_name": a.customer_name if include_pii else _mask_customer_name(a.customer_name),
            "status": p.status,
            "payment_method": p.payment_method,
            "amount_inr": str(paise_to_inr(p.amount_paise)),
        }
        for p, a in rows
    ]

    payload = {
        "reporting_date": report_date,
        "requester_role": role,
        "pii_masked": not include_pii,
        "row_count": len(report_rows),
        "gross_settled_inr": str(paise_to_inr(gross_settled_paise)),
        "refunded_inr": str(paise_to_inr(refunded_paise)),
        "reversed_inr": str(paise_to_inr(reversed_paise)),
        "net_reconciled_inr": str(paise_to_inr(net_reconciled_paise)),
        "rows": report_rows,
    }

    if log_path is not None:
        write_sandbox_log(
            log_path,
            level="INFO",
            event="report_generated",
            component="sandbox.services.reports",
            details={
                "reporting_date": report_date,
                "requester_role": role,
                "row_count": len(report_rows),
                "gross_settled_inr": payload["gross_settled_inr"],
                "net_reconciled_inr": payload["net_reconciled_inr"],
            },
        )
    return payload
