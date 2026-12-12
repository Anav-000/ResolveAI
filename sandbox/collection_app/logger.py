"""Structured JSON logger for real sandbox application events and diagnostics."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


def write_sandbox_log(
    log_path: Path,
    *,
    level: str,
    event: str,
    component: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append a real structured JSON log entry to the sandbox log file."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level.upper(),
        "component": component,
        "event": event,
        "details": details or {},
    }
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, default=str) + "\n")
    return entry


def read_sandbox_logs(
    log_path: Path,
    *,
    level: str | None = None,
    component: str | None = None,
    contains: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Read and filter recent structured entries from the sandbox log file."""
    if not log_path.exists():
        return []
    entries: list[dict[str, Any]] = []
    with log_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            raw = line.strip()
            if not raw:
                continue
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if level and str(parsed.get("level", "")).upper() != level.upper():
                continue
            if component and component.lower() not in str(parsed.get("component", "")).lower():
                continue
            if contains and contains.lower() not in raw.lower():
                continue
            entries.append(parsed)
    return entries[-limit:]
