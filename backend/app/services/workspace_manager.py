"""Isolated per-case engineering workspace, path confinement, AST patch validation, and test runner."""

import ast
from dataclasses import dataclass
import difflib
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError
from app.models import Case, EngineeringWorkspace

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sandbox.collection_app.database import init_and_seed_sandbox

BASELINE_SANDBOX_ROOT = REPO_ROOT / "sandbox"

# Source files inside sandbox/ that the agent is permitted to read
READABLE_PREFIXES = ("collection_app/", "tests/", "README.md")

# Source files inside sandbox/ that the agent is permitted to patch
# NOTE: tests/, config.py, and services/calling.py are intentionally excluded to
# preserve immutable test assertions and calling compliance rules.
MODIFIABLE_SOURCE_FILES: frozenset[str] = frozenset(
    {
        "collection_app/services/dashboard.py",
        "collection_app/services/payments.py",
        "collection_app/services/reports.py",
        "collection_app/models.py",
        "collection_app/api.py",
    }
)

ALLOWED_IMPORT_PREFIXES: tuple[str, ...] = (
    "sandbox.collection_app",
    "sqlalchemy",
    "fastapi",
    "pydantic",
    "decimal",
    "datetime",
    "zoneinfo",
    "typing",
    "pathlib",
    "collections",
    "dataclasses",
    "enum",
    "math",
)

FORBIDDEN_CALL_NAMES: frozenset[str] = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "__import__",
        "open",
        "input",
        "breakpoint",
        "globals",
        "locals",
        "vars",
        "getattr",
        "setattr",
        "delattr",
    }
)

FORBIDDEN_ATTR_NAMES: frozenset[str] = frozenset(
    {
        "__subclasses__",
        "__globals__",
        "__code__",
        "__builtins__",
        "__import__",
        "__mro__",
        "__bases__",
        "system",
        "popen",
    }
)

ALLOWED_TEST_COMMANDS: dict[str, list[str]] = {
    "sandbox_pytest_all": [
        "tests/test_payments.py",
        "tests/test_calling.py",
        "tests/test_dashboard.py",
        "tests/test_reports.py",
    ],
    "sandbox_pytest_dashboard": ["tests/test_dashboard.py"],
    "sandbox_pytest_reports": ["tests/test_reports.py"],
    "sandbox_pytest_calling": ["tests/test_calling.py"],
    "sandbox_pytest_payments": ["tests/test_payments.py"],
}


class WorkspaceSecurityError(AppError):
    """Raised when path confinement, baseline integrity, or AST safety checks fail."""

    def __init__(self, message: str, code: str = "WORKSPACE_SECURITY_VIOLATION") -> None:
        super().__init__(message=message, code=code, status_code=400)


@dataclass
class TestRunResult:
    command_identifier: str
    exit_code: int
    stdout: str
    stderr: str
    passed_count: int | None
    failed_count: int | None
    error_count: int | None
    skipped_count: int | None
    duration_ms: float
    timed_out: bool
    execution_environment: str
    fault_injection_active: bool


def _normalize_rel_path(raw_path: str) -> str:
    cleaned = raw_path.strip().replace("\\", "/")
    if cleaned.startswith("sandbox/"):
        cleaned = cleaned[len("sandbox/") :]
    return cleaned


def resolve_confined_path(sandbox_root: Path, raw_path: str) -> tuple[str, Path]:
    """
    Canonicalize a relative path within sandbox_root, rejecting absolute paths,
    traversal (`..`), and symlink escapes.
    """
    if not raw_path or "\x00" in raw_path:
        raise WorkspaceSecurityError("Empty or null-byte path is not allowed", "INVALID_PATH")

    rel = _normalize_rel_path(raw_path)
    candidate_rel = Path(rel)
    if candidate_rel.is_absolute() or rel.startswith("/") or ":" in rel.split("/")[0]:
        raise WorkspaceSecurityError(
            f"Absolute paths are forbidden: '{raw_path}'", "ABSOLUTE_PATH_FORBIDDEN"
        )
    if ".." in candidate_rel.parts:
        raise WorkspaceSecurityError(
            f"Directory traversal is forbidden: '{raw_path}'", "PATH_TRAVERSAL_FORBIDDEN"
        )

    root_resolved = sandbox_root.resolve()
    target = sandbox_root / candidate_rel

    # Check every existing segment along the path for symlinks before resolving
    probe = sandbox_root
    for part in candidate_rel.parts:
        probe = probe / part
        if probe.exists() and probe.is_symlink():
            raise WorkspaceSecurityError(
                f"Symlink escape rejected at '{probe.name}'", "SYMLINK_ESCAPE_FORBIDDEN"
            )

    target_resolved = target.resolve()
    if not target_resolved.is_relative_to(root_resolved):
        raise WorkspaceSecurityError(
            f"Path escapes sandbox root: '{raw_path}'", "PATH_ESCAPE_FORBIDDEN"
        )
    if target_resolved.is_symlink():
        raise WorkspaceSecurityError(
            f"Symlink target is forbidden: '{raw_path}'", "SYMLINK_ESCAPE_FORBIDDEN"
        )

    return rel, target_resolved


def compute_tree_hash(sandbox_dir: Path, subpaths: tuple[str, ...] = ("collection_app", "tests")) -> str:
    """Compute deterministic SHA-256 over all source and test files in a sandbox tree."""
    hasher = hashlib.sha256()
    files: list[Path] = []
    for sub in subpaths:
        base = sandbox_dir / sub
        if not base.exists():
            continue
        for p in sorted(base.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            files.append(p)
    for p in sorted(files):
        rel = p.relative_to(sandbox_dir).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(p.read_bytes())
        hasher.update(b"\x00")
    return hasher.hexdigest()


def _copy_baseline_sandbox(dest_sandbox: Path) -> None:
    if dest_sandbox.exists():
        shutil.rmtree(dest_sandbox)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "data")
    shutil.copytree(BASELINE_SANDBOX_ROOT, dest_sandbox, ignore=ignore)
    init_and_seed_sandbox(dest_sandbox, reset=True)


def get_or_create_workspace(
    db: Session,
    *,
    case: Case,
    settings: Settings,
) -> EngineeringWorkspace:
    """Return the persistent isolated workspace for a case, creating it if needed."""
    ws = (
        db.query(EngineeringWorkspace)
        .filter(EngineeringWorkspace.case_id == case.id)
        .one_or_none()
    )
    workspaces_base = (REPO_ROOT / "backend" / settings.sandbox_workspaces_dir).resolve()
    if ws is not None:
        ws_root = Path(ws.workspace_path)
        if (ws_root / "sandbox" / "collection_app").exists():
            return ws

    ws_dir_name = f"{case.reference_code.lower()}_{case.id[:8]}"
    ws_root = (workspaces_base / ws_dir_name).resolve()
    ws_sandbox = ws_root / "sandbox"
    _copy_baseline_sandbox(ws_sandbox)

    baseline_hash = compute_tree_hash(ws_sandbox)
    if ws is None:
        ws = EngineeringWorkspace(
            case_id=case.id,
            workspace_path=str(ws_root),
            baseline_hash=baseline_hash,
            current_hash=baseline_hash,
            status="active",
        )
        db.add(ws)
    else:
        ws.workspace_path = str(ws_root)
        ws.baseline_hash = baseline_hash
        ws.current_hash = baseline_hash
        ws.status = "active"
    db.flush()
    return ws


def verify_baseline_tests_intact(ws: EngineeringWorkspace) -> None:
    """Ensure immutable test files inside the workspace have not been altered."""
    ws_sandbox = Path(ws.workspace_path) / "sandbox"
    baseline_tests_hash = compute_tree_hash(BASELINE_SANDBOX_ROOT, subpaths=("tests",))
    ws_tests_hash = compute_tree_hash(ws_sandbox, subpaths=("tests",))
    if ws_tests_hash != baseline_tests_hash:
        raise WorkspaceSecurityError(
            "Workspace test suite hash mismatch: test files are immutable.",
            code="IMMUTABLE_TESTS_MODIFIED",
        )


def list_workspace_files(ws: EngineeringWorkspace) -> list[dict[str, Any]]:
    ws_sandbox = Path(ws.workspace_path) / "sandbox"
    items: list[dict[str, Any]] = []
    for p in sorted(ws_sandbox.rglob("*")):
        if not p.is_file():
            continue
        if "__pycache__" in p.parts or ".pytest_cache" in p.parts or "data" in p.parts:
            continue
        rel = p.relative_to(ws_sandbox).as_posix()
        if not rel.startswith(READABLE_PREFIXES):
            continue
        items.append(
            {
                "path": rel,
                "size_bytes": p.stat().st_size,
                "modifiable": rel in MODIFIABLE_SOURCE_FILES,
            }
        )
    return items


def read_workspace_file(
    ws: EngineeringWorkspace,
    file_path: str,
    *,
    max_bytes: int,
    start_line: int = 1,
    end_line: int | None = None,
) -> dict[str, Any]:
    ws_sandbox = Path(ws.workspace_path) / "sandbox"
    rel, target = resolve_confined_path(ws_sandbox, file_path)
    if not rel.startswith(READABLE_PREFIXES):
        raise WorkspaceSecurityError(
            f"File '{rel}' is outside the readable sandbox file allowlist",
            code="FILE_NOT_ALLOWLISTED",
        )
    if not target.exists() or not target.is_file():
        raise WorkspaceSecurityError(f"Sandbox file '{rel}' does not exist", code="FILE_NOT_FOUND")
    size = target.stat().st_size
    if size > max_bytes:
        raise WorkspaceSecurityError(
            f"File '{rel}' exceeds maximum readable size ({size} > {max_bytes} bytes)",
            code="FILE_TOO_LARGE",
        )

    lines = target.read_text(encoding="utf-8").splitlines()
    start_idx = max(0, start_line - 1)
    default_end = min(len(lines), start_idx + 120)
    end_idx = default_end if end_line is None else min(len(lines), end_line)
    numbered = "\n".join(
        f"{idx + 1}: {lines[idx]}" for idx in range(start_idx, end_idx)
    )
    return {
        "file_path": rel,
        "modifiable": rel in MODIFIABLE_SOURCE_FILES,
        "total_lines": len(lines),
        "start_line": start_idx + 1,
        "end_line": end_idx,
        "truncated": end_idx < len(lines),
        "content": numbered,
    }


def validate_python_ast(source_code: str, file_path: str) -> None:
    """Reject syntax errors, unsafe imports, dynamic exec/eval, and dunder abuse."""
    try:
        tree = ast.parse(source_code, filename=file_path)
    except SyntaxError as exc:
        raise WorkspaceSecurityError(
            f"Python syntax error in '{file_path}' at line {exc.lineno}: {exc.msg}",
            code="PATCH_SYNTAX_ERROR",
        ) from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if not alias.name.startswith(ALLOWED_IMPORT_PREFIXES):
                    raise WorkspaceSecurityError(
                        f"Disallowed import '{alias.name}' in '{file_path}'",
                        code="DISALLOWED_IMPORT",
                    )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if not mod.startswith(ALLOWED_IMPORT_PREFIXES):
                raise WorkspaceSecurityError(
                    f"Disallowed import-from '{mod}' in '{file_path}'",
                    code="DISALLOWED_IMPORT",
                )
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALL_NAMES:
                raise WorkspaceSecurityError(
                    f"Disallowed builtin call '{node.func.id}' in '{file_path}'",
                    code="DISALLOWED_CALL",
                )
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTR_NAMES:
                raise WorkspaceSecurityError(
                    f"Disallowed attribute access '{node.attr}' in '{file_path}'",
                    code="DISALLOWED_ATTRIBUTE",
                )


def prepare_and_validate_edits(
    *,
    ws: EngineeringWorkspace,
    edits: list[dict[str, str]],
    settings: Settings,
) -> tuple[dict[str, tuple[str, str]], str, list[str]]:
    """
    Validate target files, path confinement, size caps, and AST safety for candidate edits.

    Returns ({rel_path: (old_text, new_text)}, unified_diff_str, affected_files).
    """
    ws_sandbox = Path(ws.workspace_path) / "sandbox"
    verify_baseline_tests_intact(ws)

    file_changes: dict[str, tuple[str, str]] = {}
    for edit in edits:
        raw_path = edit.get("file_path", "")
        target_str = edit.get("target", "")
        replacement_str = edit.get("replacement", "")

        rel, resolved = resolve_confined_path(ws_sandbox, raw_path)
        if rel not in MODIFIABLE_SOURCE_FILES:
            raise WorkspaceSecurityError(
                f"File '{rel}' is not in MODIFIABLE_SOURCE_FILES allowlist "
                "(tests, compliance config, and platform files cannot be edited)",
                code="UNAUTHORISED_FILE_MODIFICATION",
            )
        if not resolved.exists():
            raise WorkspaceSecurityError(f"Target file '{rel}' does not exist", code="FILE_NOT_FOUND")

        current_text = file_changes[rel][1] if rel in file_changes else resolved.read_text(encoding="utf-8")
        if not target_str:
            raise WorkspaceSecurityError(
                f"Edit target for '{rel}' must be non-empty", code="INVALID_PATCH_EDIT"
            )
        occurrences = current_text.count(target_str)
        if occurrences == 0:
            raise WorkspaceSecurityError(
                f"Target snippet not found in '{rel}'", code="PATCH_TARGET_NOT_FOUND"
            )
        if occurrences > 1:
            raise WorkspaceSecurityError(
                f"Target snippet appears {occurrences} times in '{rel}'; provide more context",
                code="PATCH_TARGET_AMBIGUOUS",
            )

        updated_text = current_text.replace(target_str, replacement_str, 1)
        if len(updated_text.encode("utf-8")) > settings.sandbox_max_file_bytes:
            raise WorkspaceSecurityError(
                f"Patched file '{rel}' exceeds max file size ({settings.sandbox_max_file_bytes} bytes)",
                code="PATCH_FILE_TOO_LARGE",
            )
        if rel.endswith(".py"):
            validate_python_ast(updated_text, rel)

        orig_text = file_changes[rel][0] if rel in file_changes else current_text
        file_changes[rel] = (orig_text, updated_text)

    if not file_changes:
        raise WorkspaceSecurityError("Patch produced no file changes", code="EMPTY_PATCH")
    if len(file_changes) > settings.sandbox_max_changed_files:
        raise WorkspaceSecurityError(
            f"Patch modifies {len(file_changes)} files (max {settings.sandbox_max_changed_files})",
            code="TOO_MANY_CHANGED_FILES",
        )

    diff_chunks: list[str] = []
    for rel, (old_text, new_text) in sorted(file_changes.items()):
        if old_text == new_text:
            raise WorkspaceSecurityError(f"No actual diff in '{rel}'", code="NO_OP_PATCH")
        diff_lines = difflib.unified_diff(
            old_text.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=f"a/sandbox/{rel}",
            tofile=f"b/sandbox/{rel}",
        )
        diff_chunks.append("".join(diff_lines))

    unified_diff = "\n".join(diff_chunks)
    if len(unified_diff.encode("utf-8")) > settings.sandbox_max_patch_bytes:
        raise WorkspaceSecurityError(
            f"Patch diff exceeds max patch size ({settings.sandbox_max_patch_bytes} bytes)",
            code="PATCH_TOO_LARGE",
        )

    return file_changes, unified_diff, sorted(file_changes.keys())


def apply_changes_with_snapshot(
    *,
    ws: EngineeringWorkspace,
    patch_id: str,
    file_changes: dict[str, tuple[str, str]],
) -> tuple[str, str]:
    """Snapshot pre-patch files, apply changes to isolated workspace, and return (pre_hash, post_hash)."""
    ws_root = Path(ws.workspace_path)
    ws_sandbox = ws_root / "sandbox"
    verify_baseline_tests_intact(ws)

    pre_hash = compute_tree_hash(ws_sandbox)
    snap_dir = ws_root / ".snapshots" / patch_id
    snap_dir.mkdir(parents=True, exist_ok=True)

    for rel, (_old_text, new_text) in file_changes.items():
        _, target = resolve_confined_path(ws_sandbox, rel)
        snap_file = snap_dir / rel
        snap_file.parent.mkdir(parents=True, exist_ok=True)
        # Preserve exact raw bytes (line endings intact) for lossless rollback hash check
        snap_file.write_bytes(target.read_bytes())

        target.write_bytes(new_text.encode("utf-8"))

    post_hash = compute_tree_hash(ws_sandbox)
    ws.current_hash = post_hash
    return pre_hash, post_hash


def rollback_snapshot(
    *,
    ws: EngineeringWorkspace,
    patch_id: str,
    expected_pre_hash: str,
) -> tuple[bool, str]:
    """Restore exact pre-patch files from snapshot and verify workspace hash."""
    ws_root = Path(ws.workspace_path)
    ws_sandbox = ws_root / "sandbox"
    snap_dir = ws_root / ".snapshots" / patch_id
    if not snap_dir.exists():
        raise WorkspaceSecurityError(
            f"Rollback snapshot missing for patch '{patch_id}'",
            code="ROLLBACK_SNAPSHOT_MISSING",
        )

    for snap_file in snap_dir.rglob("*"):
        if not snap_file.is_file():
            continue
        rel = snap_file.relative_to(snap_dir).as_posix()
        _, target = resolve_confined_path(ws_sandbox, rel)
        target.write_bytes(snap_file.read_bytes())

    restored_hash = compute_tree_hash(ws_sandbox)
    ws.current_hash = restored_hash
    return restored_hash == expected_pre_hash, restored_hash


def _parse_pytest_counts(output: str) -> tuple[int | None, int | None, int | None, int | None]:
    def _extract(label: str) -> int | None:
        m = re.search(rf"(\d+)\s+{label}", output)
        return int(m.group(1)) if m else None

    return _extract("passed"), _extract("failed"), _extract("error"), _extract("skipped")


def _docker_client_env() -> dict[str, str]:
    """Minimal host environment for invoking the Docker CLI without passing app secrets."""
    env: dict[str, str] = {}
    for key in ("PATH", "SYSTEMROOT", "USERPROFILE", "HOME", "TMP", "TEMP", "DOCKER_HOST", "DOCKER_CONTEXT"):
        val = os.environ.get(key)
        if val:
            env[key] = val
    return env


def _is_docker_available(settings: Settings) -> bool:
    if not settings.sandbox_use_docker_if_available:
        return False
    env = _docker_client_env()
    try:
        info_proc = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            env=env,
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if info_proc.returncode != 0:
            return False
        img_proc = subprocess.run(
            ["docker", "image", "inspect", settings.sandbox_docker_image],
            env=env,
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        return img_proc.returncode == 0
    except Exception:
        return False


def run_workspace_tests(
    *,
    ws: EngineeringWorkspace,
    command_identifier: str,
    settings: Settings,
) -> TestRunResult:
    """
    Execute predefined sandbox pytest targets inside the isolated workspace.

    Requires Docker container isolation by default (`--network=none`, `--cap-drop=ALL`,
    non-root user, `--read-only`, resource limits, zero host secrets). Fails safely
    with `DOCKER_ISOLATION_UNAVAILABLE` unless `sandbox_allow_host_subprocess_fallback`
    is explicitly enabled.
    """
    if command_identifier not in ALLOWED_TEST_COMMANDS:
        raise WorkspaceSecurityError(
            f"Unknown or unapproved test command identifier '{command_identifier}'",
            code="UNKNOWN_TEST_COMMAND",
        )

    ws_root = Path(ws.workspace_path)
    ws_sandbox = ws_root / "sandbox"
    verify_baseline_tests_intact(ws)

    # Re-validate AST of all modifiable Python files before executing anything
    for rel in MODIFIABLE_SOURCE_FILES:
        py_file = ws_sandbox / rel
        if py_file.exists():
            validate_python_ast(py_file.read_text(encoding="utf-8"), rel)

    test_targets = ALLOWED_TEST_COMMANDS[command_identifier]
    use_docker = _is_docker_available(settings)
    if not use_docker and not settings.sandbox_allow_host_subprocess_fallback:
        raise WorkspaceSecurityError(
            "Docker sandbox isolation is unavailable (daemon unreachable or runner image missing) "
            "and host fallback execution of AI-generated Python is disabled by policy.",
            code="DOCKER_ISOLATION_UNAVAILABLE",
        )

    env_label = "docker_isolated" if use_docker else "host_subprocess_fallback_dev_only"

    start = time.perf_counter()
    timed_out = False
    stdout = ""
    stderr = ""
    exit_code = 1
    container_name: str | None = None

    if use_docker:
        container_name = f"resolveai-test-{ws.id[:8]}-{uuid4().hex[:8]}"
        sandbox_abs = ws_sandbox.resolve()
        mount_source_str = str(sandbox_abs)
        if settings.sandbox_docker_host_workspaces_dir:
            ws_base = Path(settings.sandbox_workspaces_dir).resolve()
            try:
                rel_sub = sandbox_abs.relative_to(ws_base).as_posix()
                host_root = settings.sandbox_docker_host_workspaces_dir.rstrip("/\\")
                mount_source_str = f"{host_root}/{rel_sub}"
            except ValueError:
                mount_source_str = str(sandbox_abs)
        cmd = [
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--network=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--pids-limit=128",
            "--memory=256m",
            "--cpus=1.0",
            "--user",
            "10001:10001",
            "-e",
            "PYTHONPATH=/work",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "HOME=/tmp",
        ]
        if ws.fault_injection_enabled:
            cmd.extend(["-e", "RESOLVEAI_EVAL_FAULT_INJECTION=true"])
        cmd.extend(
            [
                "-v",
                f"{mount_source_str}:/work/sandbox:ro",
                "-w",
                "/work/sandbox",
                settings.sandbox_docker_image,
                "python",
                "-m",
                "pytest",
                "-o",
                "cache_dir=/tmp/pytest_cache",
                *test_targets,
            ]
        )
        clean_env = _docker_client_env()
    else:
        cmd = [sys.executable, "-m", "pytest", *test_targets]
        clean_env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "PYTHONPATH": str(ws_root),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        if ws.fault_injection_enabled:
            clean_env["RESOLVEAI_EVAL_FAULT_INJECTION"] = "true"

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(ws_sandbox),
            env=clean_env,
            capture_output=True,
            text=True,
            timeout=settings.sandbox_test_timeout_seconds,
            shell=False,
            check=False,
        )
        exit_code = proc.returncode
        stdout = proc.stdout[-16000:]
        stderr = proc.stderr[-8000:]
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        exit_code = 124
        stdout = (exc.stdout or "")[-8000:] if isinstance(exc.stdout, str) else ""
        stderr = f"Test execution timed out after {settings.sandbox_test_timeout_seconds}s"
        if container_name:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                env=_docker_client_env(),
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )

    duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
    passed, failed, errors, skipped = _parse_pytest_counts(stdout)

    return TestRunResult(
        command_identifier=command_identifier,
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        passed_count=passed,
        failed_count=failed,
        error_count=errors,
        skipped_count=skipped,
        duration_ms=duration_ms,
        timed_out=timed_out,
        execution_environment=env_label,
        fault_injection_active=ws.fault_injection_enabled,
    )
