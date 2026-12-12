"""Outbound calling eligibility service enforcing fictional 08:00-19:00 policy."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sandbox.collection_app.config import SandboxConfig
from sandbox.collection_app.logger import write_sandbox_log

ELIGIBLE_ROLES = frozenset({"agent", "senior_agent", "supervisor"})

_FALLBACK_OFFSETS = {
    "Asia/Kolkata": timezone(timedelta(hours=5, minutes=30), name="IST"),
    "UTC": timezone.utc,
}


def _resolve_tz(tz_name: str) -> Any:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        if tz_name in _FALLBACK_OFFSETS:
            return _FALLBACK_OFFSETS[tz_name]
        raise


def check_calling_eligibility(
    *,
    config: SandboxConfig,
    agent_role: str = "agent",
    customer_timezone: str | None = None,
    local_time_iso: str | None = None,
    log_path: Path | None = None,
) -> dict[str, Any]:
    """
    Evaluate whether outbound collection calling is allowed at the given time.

    Organizational policy (fictional sample rule): outbound calls permitted strictly
    between 08:00 (inclusive) and 19:00 / 7:00 PM (exclusive) in customer's local timezone.
    """
    tz_name = customer_timezone or config.timezone_name
    tz = _resolve_tz(tz_name)

    if local_time_iso:
        parsed = datetime.fromisoformat(local_time_iso)
        if parsed.tzinfo is None:
            local_dt = parsed.replace(tzinfo=tz)
        else:
            local_dt = parsed.astimezone(tz)
    else:
        local_dt = datetime.now(tz)

    role_normalized = agent_role.strip().lower()
    if role_normalized not in ELIGIBLE_ROLES:
        result = {
            "allowed": False,
            "reason_code": "ROLE_NOT_ELIGIBLE",
            "message": f"Role '{agent_role}' is not authorized to place outbound collection calls.",
            "policy_name": "outbound-calling-hours-policy",
            "permitted_window": f"{config.calling_start_hour:02d}:00-{config.calling_end_hour:02d}:00",
            "customer_timezone": tz_name,
            "evaluated_local_time": local_dt.isoformat(),
        }
    else:
        minute_of_day = local_dt.hour * 60 + local_dt.minute
        start_minute = config.calling_start_hour * 60
        end_minute = config.calling_end_hour * 60
        within_window = start_minute <= minute_of_day < end_minute

        if within_window:
            result = {
                "allowed": True,
                "reason_code": "WITHIN_CALLING_WINDOW",
                "message": "Outbound call permitted within organizational calling hours (08:00-19:00).",
                "policy_name": "outbound-calling-hours-policy",
                "permitted_window": f"{config.calling_start_hour:02d}:00-{config.calling_end_hour:02d}:00",
                "customer_timezone": tz_name,
                "evaluated_local_time": local_dt.isoformat(),
            }
        else:
            result = {
                "allowed": False,
                "reason_code": "OUTSIDE_CALLING_WINDOW",
                "message": (
                    f"Outbound calling blocked outside {config.calling_start_hour:02d}:00-"
                    f"{config.calling_end_hour:02d}:00 ({tz_name}) per fictional organizational policy."
                ),
                "policy_name": "outbound-calling-hours-policy",
                "permitted_window": f"{config.calling_start_hour:02d}:00-{config.calling_end_hour:02d}:00",
                "customer_timezone": tz_name,
                "evaluated_local_time": local_dt.isoformat(),
            }

    if log_path is not None:
        write_sandbox_log(
            log_path,
            level="INFO" if result["allowed"] else "WARNING",
            event="calling_eligibility_checked",
            component="sandbox.services.calling",
            details=result,
        )
    return result
