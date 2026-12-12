"""Genuine Git branch/commit workflow and approval-gated GitHub Pull Request integration."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
from typing import Any

import httpx

from app.core.config import Settings
from app.core.exceptions import AppError
from app.models import (
    Case,
    EngineeringInvestigation,
    EngineeringReview,
    EngineeringWorkspace,
    PatchAttempt,
    TestExecution,
)
from app.services.workspace_manager import (
    BASELINE_SANDBOX_ROOT,
    MODIFIABLE_SOURCE_FILES,
    compute_tree_hash,
)


@dataclass
class GitBranchResult:
    branch_name: str
    commit_sha: str
    git_diff: str
    committed_files: list[str]


def _is_github_configured(settings: Settings) -> tuple[bool, str | None]:
    token = (settings.github_token or "").strip()
    owner = (settings.github_repo_owner or "").strip()
    repo = (settings.github_repo_name or "").strip()
    if not token or "your_" in token.lower():
        return False, "GITHUB_TOKEN is not configured"
    if not owner or "your_" in owner.lower() or not repo or "your_" in repo.lower():
        return False, "GITHUB_REPO_OWNER / GITHUB_REPO_NAME are not configured"
    return True, None


def _redact(text: str, secret: str | None) -> str:
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


def _clean_git_env() -> dict[str, str]:
    env = {"GIT_TERMINAL_PROMPT": "0"}
    for key in ("PATH", "SYSTEMROOT", "HOME", "USERPROFILE", "TMP", "TEMP"):
        val = os.environ.get(key)
        if val:
            env[key] = val
    return env


def _run_git(args: list[str], cwd: Path, secret: str | None = None) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        env=_clean_git_env(),
        capture_output=True,
        text=True,
        shell=False,
        check=False,
    )
    if secret:
        proc.stdout = _redact(proc.stdout, secret)
        proc.stderr = _redact(proc.stderr, secret)
    return proc


def _handle_remove_readonly(func: Any, path: str, _exc: BaseException) -> None:
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _prepare_review_repo(review_repo: Path, settings: Settings) -> None:
    """
    Prepare an isolated review repository rooted at the sandbox baseline.
    When GitHub is configured, clone the dedicated sandbox remote base branch
    so the resulting branch shares commit history with the remote repository
    (never keeping credentials in `.git/config`). Otherwise create an isolated
    local snapshot repository for offline verification.
    """
    if review_repo.exists():
        shutil.rmtree(review_repo, onexc=_handle_remove_readonly)

    configured, _ = _is_github_configured(settings)
    if configured:
        owner = (settings.github_repo_owner or "").strip()
        repo = (settings.github_repo_name or "").strip()
        token = (settings.github_token or "").strip()
        auth_url = f"https://x-access-token:{token}@github.com/{owner}/{repo}.git"
        safe_url = f"https://github.com/{owner}/{repo}.git"

        review_repo.parent.mkdir(parents=True, exist_ok=True)
        clone_proc = _run_git(
            [
                "-c",
                "core.autocrlf=false",
                "clone",
                "--branch",
                settings.github_base_branch,
                "--single-branch",
                "--depth",
                "1",
                auth_url,
                str(review_repo),
            ],
            cwd=review_repo.parent,
            secret=token,
        )
        if clone_proc.returncode != 0:
            raise AppError(
                message=f"Failed to clone sandbox remote '{owner}/{repo}' ({settings.github_base_branch}): {clone_proc.stderr.strip()}",
                code="GIT_REMOTE_CLONE_FAILED",
                status_code=502,
            )

        # Strip credentials from .git/config immediately after cloning
        _run_git(["remote", "set-url", "origin", safe_url], review_repo, secret=token)
        _run_git(["config", "core.autocrlf", "false"], review_repo)
        _run_git(["config", "user.name", "ResolveAI Engineering Bot"], review_repo)
        _run_git(["config", "user.email", "resolveai-bot@resolveai.local"], review_repo)

        remote_sandbox = review_repo / "sandbox"
        if not remote_sandbox.is_dir():
            raise AppError(
                message=f"Remote repository '{owner}/{repo}' is missing the 'sandbox/' baseline directory",
                code="REMOTE_BASELINE_MISSING",
                status_code=409,
            )

        def _lf_hash(root: Path) -> str:
            import hashlib

            h = hashlib.sha256()
            files = [
                p
                for sub in ("collection_app", "tests")
                if (root / sub).exists()
                for p in sorted((root / sub).rglob("*.py"))
                if "__pycache__" not in p.parts
            ]
            for p in sorted(files):
                h.update(p.relative_to(root).as_posix().encode("utf-8"))
                h.update(b"\x00")
                h.update(p.read_bytes().replace(b"\r\n", b"\n"))
                h.update(b"\x00")
            return h.hexdigest()

        if _lf_hash(remote_sandbox) != _lf_hash(BASELINE_SANDBOX_ROOT):
            raise AppError(
                message=f"Remote repository '{owner}/{repo}' sandbox baseline does not match ResolveAI local baseline",
                code="REMOTE_BASELINE_MISMATCH",
                status_code=409,
            )
        return

    review_repo.mkdir(parents=True, exist_ok=True)
    init_proc = _run_git(["init", "-b", settings.github_base_branch], review_repo)
    if init_proc.returncode != 0:
        init_proc = _run_git(["init"], review_repo)
        if init_proc.returncode != 0:
            raise AppError(
                message=f"Failed to initialize sandbox Git repo: {init_proc.stderr.strip()}",
                code="GIT_INIT_FAILED",
                status_code=500,
            )
        _run_git(["checkout", "-b", settings.github_base_branch], review_repo)

    _run_git(["config", "user.name", "ResolveAI Engineering Bot"], review_repo)
    _run_git(["config", "user.email", "resolveai-bot@resolveai.local"], review_repo)

    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "data")
    shutil.copytree(BASELINE_SANDBOX_ROOT, review_repo / "sandbox", ignore=ignore)
    _run_git(["add", "sandbox"], review_repo)
    base_commit = _run_git(
        ["commit", "-m", "chore(sandbox): baseline collection sandbox snapshot"], review_repo
    )
    if base_commit.returncode != 0:
        raise AppError(
            message=f"Failed to commit baseline sandbox snapshot: {base_commit.stderr.strip()}",
            code="GIT_COMMIT_FAILED",
            status_code=500,
        )


def create_isolated_fix_branch_and_commit(
    *,
    case: Case,
    ws: EngineeringWorkspace,
    patch: PatchAttempt,
    settings: Settings,
) -> GitBranchResult:
    """
    Create a dedicated sandbox Git fix branch inside the workspace,
    commit ONLY validated sandbox changes, and return the real branch, commit SHA, and diff.

    Never switches or mutates ResolveAI's main working directory branch and never
    includes platform source or secret files.
    """
    ws_root = Path(ws.workspace_path)
    ws_sandbox = ws_root / "sandbox"
    review_repo = ws_root / "git_review"
    _prepare_review_repo(review_repo, settings)

    safe_ref = re.sub(r"[^a-z0-9-]+", "-", case.reference_code.lower()).strip("-")
    branch_name = f"{settings.github_allowed_branch_prefix}{safe_ref}-{patch.id[:8]}"
    if not branch_name.startswith(settings.github_allowed_branch_prefix):
        raise AppError(
            message="Generated branch name violates allowed branch prefix policy",
            code="INVALID_GIT_BRANCH",
            status_code=400,
        )

    _run_git(["checkout", "-b", branch_name], review_repo)

    affected = json.loads(patch.affected_files_json)
    committed_files: list[str] = []
    for rel in affected:
        if rel not in MODIFIABLE_SOURCE_FILES:
            raise AppError(
                message=f"Refusing to commit non-allowlisted file '{rel}'",
                code="UNAUTHORISED_GIT_FILE",
                status_code=400,
            )
        src_file = ws_sandbox / rel
        dst_file = review_repo / "sandbox" / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)
        committed_files.append(f"sandbox/{rel}")

    add_proc = _run_git(["add", *committed_files], review_repo)
    if add_proc.returncode != 0:
        raise AppError(
            message=f"Failed to stage sandbox changes: {add_proc.stderr.strip()}",
            code="GIT_ADD_FAILED",
            status_code=500,
        )

    diff_proc = _run_git(["diff", "--cached"], review_repo)
    git_diff = diff_proc.stdout
    names_proc = _run_git(["diff", "--cached", "--name-only"], review_repo)
    staged_names = [line.strip() for line in names_proc.stdout.splitlines() if line.strip()]
    allowed_staged = {f"sandbox/{rel}" for rel in MODIFIABLE_SOURCE_FILES}
    if not staged_names or any(name not in allowed_staged for name in staged_names):
        raise AppError(
            message=f"Staged diff contains unexpected or empty files: {staged_names}",
            code="UNAUTHORISED_GIT_DIFF",
            status_code=400,
        )

    commit_msg = f"fix(sandbox): resolve {case.reference_code} (patch attempt #{patch.attempt_number})"
    commit_proc = _run_git(["commit", "-m", commit_msg], review_repo)
    if commit_proc.returncode != 0:
        raise AppError(
            message=f"Failed to commit sandbox changes: {commit_proc.stderr.strip()}",
            code="GIT_COMMIT_FAILED",
            status_code=500,
        )

    sha_proc = _run_git(["rev-parse", "HEAD"], review_repo)
    commit_sha = sha_proc.stdout.strip()
    ws.git_branch = branch_name
    return GitBranchResult(
        branch_name=branch_name,
        commit_sha=commit_sha,
        git_diff=git_diff,
        committed_files=committed_files,
    )


def create_github_pr_if_configured(
    *,
    case: Case,
    investigation: EngineeringInvestigation,
    review: EngineeringReview,
    patch: PatchAttempt,
    ws: EngineeringWorkspace,
    latest_test: TestExecution | None,
    settings: Settings,
) -> EngineeringReview:
    """
    Enforce test-pass + human-approval + allowlist prerequisites, push branch, and
    open a real GitHub PR when credentials/repo are configured.
    Never invents a PR URL.
    """
    if latest_test is None or latest_test.exit_code != 0 or latest_test.timed_out:
        raise AppError(
            message="Cannot create pull request: regression tests have not passed",
            code="TESTS_NOT_PASSED",
            status_code=409,
        )
    if review.approval_status != "approved":
        raise AppError(
            message="Cannot create pull request before explicit human engineering approval",
            code="APPROVAL_REQUIRED",
            status_code=403,
        )
    if patch.application_status != "applied":
        raise AppError(
            message="Cannot create pull request for a patch that is not currently applied",
            code="PATCH_NOT_APPLIED",
            status_code=409,
        )

    configured, missing_reason = _is_github_configured(settings)
    if not configured:
        if not review.git_branch or not review.commit_sha:
            branch_res = create_isolated_fix_branch_and_commit(
                case=case, ws=ws, patch=patch, settings=settings
            )
            review.git_branch = branch_res.branch_name
            review.commit_sha = branch_res.commit_sha
            review.git_diff = branch_res.git_diff
        review.integration_status = "local_branch_only_github_unconfigured"
        review.failure_details = (
            f"{missing_reason}. Genuine local Git branch '{review.git_branch}' "
            f"(commit {review.commit_sha}) is ready; remote GitHub PR creation is pending configuration."
        )
        return review

    review_repo = Path(ws.workspace_path) / "git_review"
    has_origin = (
        review_repo.exists()
        and _run_git(["remote", "get-url", "origin"], review_repo).returncode == 0
    )
    if not review.git_branch or not review.commit_sha or not has_origin:
        branch_res = create_isolated_fix_branch_and_commit(
            case=case, ws=ws, patch=patch, settings=settings
        )
        review.git_branch = branch_res.branch_name
        review.commit_sha = branch_res.commit_sha
        review.git_diff = branch_res.git_diff

    owner = (settings.github_repo_owner or "").strip()
    repo = (settings.github_repo_name or "").strip()
    token = (settings.github_token or "").strip()
    remote_url = f"https://x-access-token:{token}@github.com/{owner}/{repo}.git"

    # Push isolated fix branch without exposing token in logs/DB
    push_proc = _run_git(
        ["push", remote_url, f"HEAD:refs/heads/{review.git_branch}"],
        cwd=review_repo,
        secret=token,
    )
    if push_proc.returncode != 0:
        review.integration_status = "pr_failed"
        review.failure_details = f"Git push failed: {push_proc.stderr.strip()}"
        return review

    pr_body = (
        f"## ResolveAI Autonomous Sandbox Fix — {case.reference_code}\n\n"
        f"**Root Cause**: {investigation.root_cause_hypothesis or 'See investigation summary'}\n\n"
        f"**Patch Rationale**: {patch.rationale}\n\n"
        f"**Regression Tests**: `{latest_test.command_identifier}` exited with code `0` "
        f"({latest_test.passed_count} passed, {latest_test.failed_count or 0} failed) "
        f"in `{latest_test.execution_environment}`.\n\n"
        f"**Human Approver**: `{review.approver_identity}`\n"
    )
    api_url = f"https://api.github.com/repos/{owner}/{repo}/pulls"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                api_url,
                headers=headers,
                json={
                    "title": f"[{case.reference_code}] {case.title}",
                    "head": review.git_branch,
                    "base": settings.github_base_branch,
                    "body": pr_body,
                },
            )
        if resp.status_code in (200, 201):
            pr_data: dict[str, Any] = resp.json()
            review.pr_url = pr_data.get("html_url")
            review.integration_status = "pr_created"
            review.failure_details = None
        else:
            review.integration_status = "pr_failed"
            review.failure_details = f"GitHub API returned {resp.status_code}: {resp.text[:400]}"
    except Exception as exc:
        review.integration_status = "pr_failed"
        review.failure_details = f"GitHub PR request error: {type(exc).__name__}"

    return review
