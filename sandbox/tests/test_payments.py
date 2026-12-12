"""Tests for deterministic seeded payment records."""

from fastapi.testclient import TestClient


def test_seeded_payments_for_reporting_date(sandbox_client: TestClient) -> None:
    res = sandbox_client.get("/payments", params={"date": "2026-12-11"})
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 11

    settled = [p for p in body["items"] if p["status"] == "settled"]
    reversed_items = [p for p in body["items"] if p["status"] == "reversed"]
    pending = [p for p in body["items"] if p["status"] == "pending"]
    refunded = [p for p in body["items"] if p["status"] == "refunded"]

    assert sum(p["amount_paise"] for p in settled) == 121_000_000
    assert sum(p["amount_paise"] for p in reversed_items) == 24_000_000
    assert sum(p["amount_paise"] for p in pending) == 15_000_000
    assert sum(p["amount_paise"] for p in refunded) == 3_500_000


def test_filter_reversed_payments_only(sandbox_client: TestClient) -> None:
    res = sandbox_client.get("/payments", params={"date": "2026-12-11", "status": "reversed"})
    assert res.status_code == 200
    assert res.json()["count"] == 3
