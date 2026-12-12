"""Boundary tests for fictional 08:00-19:00 outbound calling hours policy."""

from fastapi.testclient import TestClient
import pytest


@pytest.mark.parametrize(
    ("local_time", "expected_allowed", "expected_code"),
    [
        ("2026-12-11T07:59:00+05:30", False, "OUTSIDE_CALLING_WINDOW"),
        ("2026-12-11T08:00:00+05:30", True, "WITHIN_CALLING_WINDOW"),
        ("2026-12-11T18:59:00+05:30", True, "WITHIN_CALLING_WINDOW"),
        ("2026-12-11T19:00:00+05:30", False, "OUTSIDE_CALLING_WINDOW"),
        ("2026-12-11T19:30:00+05:30", False, "OUTSIDE_CALLING_WINDOW"),
    ],
)
def test_calling_hours_boundaries(
    sandbox_client: TestClient,
    local_time: str,
    expected_allowed: bool,
    expected_code: str,
) -> None:
    res = sandbox_client.post(
        "/calling/eligibility",
        json={
            "agent_role": "agent",
            "customer_timezone": "Asia/Kolkata",
            "local_time_iso": local_time,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["allowed"] is expected_allowed
    assert data["reason_code"] == expected_code


def test_ineligible_role_blocked(sandbox_client: TestClient) -> None:
    res = sandbox_client.post(
        "/calling/eligibility",
        json={
            "agent_role": "viewer",
            "customer_timezone": "Asia/Kolkata",
            "local_time_iso": "2026-12-11T10:00:00+05:30",
        },
    )
    assert res.status_code == 200
    assert res.json()["allowed"] is False
    assert res.json()["reason_code"] == "ROLE_NOT_ELIGIBLE"
