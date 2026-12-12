"""Configuration for the isolated collection management sandbox application."""

from dataclasses import dataclass
import os
from pathlib import Path

SANDBOX_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class SandboxConfig:
    """Typed sandbox runtime settings."""

    db_path: Path
    log_path: Path
    timezone_name: str = "Asia/Kolkata"
    calling_start_hour: int = 8
    calling_end_hour: int = 19
    fault_injection_enabled: bool = False


def get_sandbox_config(workspace_root: Path | None = None) -> SandboxConfig:
    """Resolve sandbox paths relative to a workspace root or default sandbox directory."""
    root = workspace_root or SANDBOX_DIR
    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    fault_flag = os.environ.get("RESOLVEAI_EVAL_FAULT_INJECTION", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    return SandboxConfig(
        db_path=data_dir / "sandbox.db",
        log_path=data_dir / "sandbox_app.log",
        fault_injection_enabled=fault_flag,
    )
