"""Independent regression tests for report generation & controlled fault-injection gate."""

import os

from fastapi.testclient import TestClient
import pytest


def test_report_denies_unauthorized_agent_role(sandbox_client: TestClient) -> None:
    res = sandbox_client.get("/reports/collection", params={"role": "agent"})
    assert res.status_code == 403


def test_report_masks_pii_by_default(sandbox_client: TestClient) -> None:
    res = sandbox_client.get("/reports/collection", params={"role": "supervisor"})
    assert res.status_code == 200
    data = res.json()
    assert data["pii_masked"] is True
    assert all(row["account_ref"].startswith("***-") for row in data["rows"])


def test_report_gross_settled_excludes_pending(sandbox_client: TestClient) -> None:
    res = sandbox_client.get(
        "/reports/collection", params={"role": "finance_analyst", "date": "2026-12-11"}
    )
    assert res.status_code == 200
    assert res.json()["gross_settled_inr"] == "1210000.00"


def test_report_net_reconciled_subtracts_refunded(sandbox_client: TestClient) -> None:
    res = sandbox_client.get(
        "/reports/collection", params={"role": "finance_analyst", "date": "2026-12-11"}
    )
    assert res.status_code == 200
    # 12,10,000.00 settled - 35,000.00 refunded = 11,75,000.00
    assert res.json()["net_reconciled_inr"] == "1175000.00"


def test_evaluation_only_fault_injection_gate() -> None:
    """
    Disabled by default. When RESOLVEAI_EVAL_FAULT_INJECTION=true is explicitly set
    by an evaluation harness, triggers a controlled failure for deterministic Scenario 5 verification.
    """
    enabled = os.environ.get("RESOLVEAI_EVAL_FAULT_INJECTION", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    if not enabled:
        pytest.skip("Evaluation fault injection disabled by default")
    pytest.fail(
        "[EVALUATION_ONLY_FAULT_INJECTION] Controlled failure injected to verify "
        "sandbox rollback, bounded retry, and human escalation."
    )
