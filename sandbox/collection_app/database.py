"""Deterministic synthetic seed data and SQLite session factory for the sandbox."""

from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from sandbox.collection_app.config import get_sandbox_config
from sandbox.collection_app.logger import write_sandbox_log
from sandbox.collection_app.models import CustomerAccount, PaymentRecord, SandboxBase

DEFAULT_REPORTING_DATE = "2026-12-11"

SYNTHETIC_ACCOUNTS: list[dict[str, Any]] = [
    {
        "account_ref": "ACC-1001",
        "customer_name": "Aarav Mehta",
        "segment": "retail_auto",
        "delinquent_principal_paise": 65_000_000,
        "timezone": "Asia/Kolkata",
    },
    {
        "account_ref": "ACC-1002",
        "customer_name": "Priya Nair",
        "segment": "sme_working_capital",
        "delinquent_principal_paise": 120_000_000,
        "timezone": "Asia/Kolkata",
    },
    {
        "account_ref": "ACC-1003",
        "customer_name": "Rohan Kulkarni",
        "segment": "personal_loan",
        "delinquent_principal_paise": 45_000_000,
        "timezone": "Asia/Kolkata",
    },
    {
        "account_ref": "ACC-1004",
        "customer_name": "Neha Sharma",
        "segment": "sme_working_capital",
        "delinquent_principal_paise": 80_000_000,
        "timezone": "Asia/Kolkata",
    },
]

# Deterministic monetary totals for 2026-12-11:
# - SETTLED: 5 payments totaling INR 12,10,000.00 (121_000_000 paise)
# - REVERSED: 3 ACH payments totaling INR 2,40,000.00 (24_000_000 paise)
# - PENDING: 2 payments totaling INR 1,50,000.00 (15_000_000 paise)
# - REFUNDED: 1 payment totaling INR 35,000.00 (3_500_000 paise)
SYNTHETIC_PAYMENTS: list[dict[str, Any]] = [
    {
        "payment_ref": "PAY-20261211-001",
        "account_ref": "ACC-1001",
        "amount_paise": 25_000_000,  # INR 2,50,000
        "status": "settled",
        "payment_method": "neft",
        "transaction_date": "2026-12-11",
        "reversal_reason": None,
        "reversed_at": None,
    },
    {
        "payment_ref": "PAY-20261211-002",
        "account_ref": "ACC-1002",
        "amount_paise": 41_000_000,  # INR 4,10,000
        "status": "settled",
        "payment_method": "ach",
        "transaction_date": "2026-12-11",
        "reversal_reason": None,
        "reversed_at": None,
    },
    {
        "payment_ref": "PAY-20261211-003",
        "account_ref": "ACC-1003",
        "amount_paise": 18_000_000,  # INR 1,80,000
        "status": "settled",
        "payment_method": "upi",
        "transaction_date": "2026-12-11",
        "reversal_reason": None,
        "reversed_at": None,
    },
    {
        "payment_ref": "PAY-20261211-004",
        "account_ref": "ACC-1004",
        "amount_paise": 22_000_000,  # INR 2,20,000
        "status": "settled",
        "payment_method": "neft",
        "transaction_date": "2026-12-11",
        "reversal_reason": None,
        "reversed_at": None,
    },
    {
        "payment_ref": "PAY-20261211-005",
        "account_ref": "ACC-1002",
        "amount_paise": 15_000_000,  # INR 1,50,000
        "status": "settled",
        "payment_method": "upi",
        "transaction_date": "2026-12-11",
        "reversal_reason": None,
        "reversed_at": None,
    },
    {
        "payment_ref": "PAY-20261211-006",
        "account_ref": "ACC-1001",
        "amount_paise": 9_000_000,  # INR 90,000
        "status": "reversed",
        "payment_method": "ach",
        "transaction_date": "2026-12-11",
        "reversal_reason": "ACH insufficient funds return (R01)",
        "reversed_at": "2026-12-11T16:40:00+05:30",
    },
    {
        "payment_ref": "PAY-20261211-007",
        "account_ref": "ACC-1003",
        "amount_paise": 8_500_000,  # INR 85,000
        "status": "reversed",
        "payment_method": "ach",
        "transaction_date": "2026-12-11",
        "reversal_reason": "ACH mandate cancelled by payer",
        "reversed_at": "2026-12-11T17:15:00+05:30",
    },
    {
        "payment_ref": "PAY-20261211-008",
        "account_ref": "ACC-1004",
        "amount_paise": 6_500_000,  # INR 65,000
        "status": "reversed",
        "payment_method": "ach",
        "transaction_date": "2026-12-11",
        "reversal_reason": "ACH clearing bounce",
        "reversed_at": "2026-12-11T18:05:00+05:30",
    },
    {
        "payment_ref": "PAY-20261211-009",
        "account_ref": "ACC-1001",
        "amount_paise": 7_500_000,  # INR 75,000
        "status": "pending",
        "payment_method": "ach",
        "transaction_date": "2026-12-11",
        "reversal_reason": None,
        "reversed_at": None,
    },
    {
        "payment_ref": "PAY-20261211-010",
        "account_ref": "ACC-1003",
        "amount_paise": 7_500_000,  # INR 75,000
        "status": "pending",
        "payment_method": "upi",
        "transaction_date": "2026-12-11",
        "reversal_reason": None,
        "reversed_at": None,
    },
    {
        "payment_ref": "PAY-20261211-011",
        "account_ref": "ACC-1002",
        "amount_paise": 3_500_000,  # INR 35,000
        "status": "refunded",
        "payment_method": "card",
        "transaction_date": "2026-12-11",
        "reversal_reason": "Duplicate debit refunded to customer",
        "reversed_at": "2026-12-11T18:45:00+05:30",
    },
    # Prior date record for date filtering tests
    {
        "payment_ref": "PAY-20261210-001",
        "account_ref": "ACC-1004",
        "amount_paise": 30_000_000,  # INR 3,00,000
        "status": "settled",
        "payment_method": "neft",
        "transaction_date": "2026-12-10",
        "reversal_reason": None,
        "reversed_at": None,
    },
]


def create_sandbox_engine(db_path: Path) -> Engine:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn: Any, _rec: Any) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return engine


def init_and_seed_sandbox(
    workspace_root: Path | None = None,
    *,
    reset: bool = False,
) -> dict[str, Any]:
    """Create sandbox schema and seed deterministic synthetic records."""
    cfg = get_sandbox_config(workspace_root)
    if reset and cfg.db_path.exists():
        cfg.db_path.unlink()
    if reset and cfg.log_path.exists():
        cfg.log_path.unlink()

    engine = create_sandbox_engine(cfg.db_path)
    try:
        SandboxBase.metadata.create_all(bind=engine)
        SessionMaker = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)
        with SessionMaker() as db:
            acct_map: dict[str, CustomerAccount] = {}
            created_accounts = 0
            for item in SYNTHETIC_ACCOUNTS:
                existing = (
                    db.query(CustomerAccount)
                    .filter(CustomerAccount.account_ref == item["account_ref"])
                    .one_or_none()
                )
                if existing is None:
                    existing = CustomerAccount(**item)
                    db.add(existing)
                    db.flush()
                    created_accounts += 1
                acct_map[item["account_ref"]] = existing

            created_payments = 0
            for p in SYNTHETIC_PAYMENTS:
                if (
                    db.query(PaymentRecord)
                    .filter(PaymentRecord.payment_ref == p["payment_ref"])
                    .one_or_none()
                    is None
                ):
                    acct = acct_map[p["account_ref"]]
                    db.add(
                        PaymentRecord(
                            payment_ref=p["payment_ref"],
                            account_id=acct.id,
                            amount_paise=p["amount_paise"],
                            status=p["status"],
                            payment_method=p["payment_method"],
                            transaction_date=p["transaction_date"],
                            reversal_reason=p["reversal_reason"],
                            reversed_at=p["reversed_at"],
                        )
                    )
                    created_payments += 1

            db.commit()

        if created_accounts or created_payments or reset:
            write_sandbox_log(
                cfg.log_path,
                level="INFO",
                event="sandbox_seeded",
                component="sandbox.database",
                details={
                    "created_accounts": created_accounts,
                    "created_payments": created_payments,
                    "reset": reset,
                },
            )
        return {
            "db_path": str(cfg.db_path),
            "created_accounts": created_accounts,
            "created_payments": created_payments,
        }
    finally:
        engine.dispose()
