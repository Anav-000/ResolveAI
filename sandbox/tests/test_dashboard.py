"""Independent regression tests for collection dashboard aggregation (Bug A target)."""

from fastapi.testclient import TestClient


def test_dashboard_excludes_reversed_payments_for_reporting_date(
    sandbox_client: TestClient,
) -> None:
    res = sandbox_client.get("/dashboard/summary", params={"date": "2026-12-11"})
    assert res.status_code == 200
    data = res.json()

    # Expected settled total: INR 12,10,000.00 (5 settled payments)
    # Reversed total: INR 2,40,000.00 (3 reversed ACH payments) must NOT be counted as collected
    assert data["daily_collected_paise"] == 121_000_000
    assert data["daily_collected_inr"] == "1210000.00"
    assert data["successful_payment_count"] == 5
    assert data["reversed_payment_inr"] == "240000.00"
    assert data["reversed_payment_count"] == 3
    assert data["pending_payment_inr"] == "150000.00"


def test_dashboard_date_filtering(sandbox_client: TestClient) -> None:
    res = sandbox_client.get("/dashboard/summary", params={"date": "2026-12-10"})
    assert res.status_code == 200
    data = res.json()
    assert data["daily_collected_inr"] == "300000.00"
    assert data["successful_payment_count"] == 1
