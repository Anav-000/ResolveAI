"""Genuine Git branch/commit workflow and approval-gated GitHub Pull Request integration."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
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
from app.services.workspace_manager import BASELINE_SANDBOX_ROOT, MODIFIABLE_SOURCE_FILES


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


def _run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        shell=False,
        check=False,
    )


def create_isolated_fix_branch_and_commit(
    *,
    case: Case,
    ws: EngineeringWorkspace,
    patch: PatchAttempt,
    settings: Settings,
) -> GitBranchResult:
    """
    Create a dedicated sandbox Git repository and fix branch inside the workspace,
    commit ONLY validated sandbox changes, and return the real branch, commit SHA, and diff.

    Never switches or mutates ResolveAI's main working directory branch and never
    includes platform source or secret files.
    """
    ws_root = Path(ws.workspace_path)
    ws_sandbox = ws_root / "sandbox"
    review_repo = ws_root / "git_review"
    if review_repo.exists():
        shutil.rmtree(review_repo, ignore_errors=True)
    review_repo.mkdir(parents=True, exist_ok=True)

    # Initialize a dedicated sandbox-only repository with baseline sandbox files
    init_proc = _run_git(["init", "-b", settings.github_base_branch], review_repo)
    if init_proc.returncode != 0:
        # Fallback for older git versions without -b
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

    if not review.git_branch or not review.commit_sha:
        branch_res = create_isolated_fix_branch_and_commit(
            case=case, ws=ws, patch=patch, settings=settings
        )
        review.git_branch = branch_res.branch_name
        review.commit_sha = branch_res.commit_sha
        review.git_diff = branch_res.git_diff

    configured, missing_reason = _is_github_configured(settings)
    if not configured:
        review.integration_status = "local_branch_only_github_unconfigured"
        review.failure_details = (
            f"{missing_reason}. Genuine local Git branch '{review.git_branch}' "
            f"(commit {review.commit_sha}) is ready; remote GitHub PR creation is pending configuration."
        )
        return review

    owner = (settings.github_repo_owner or "").strip()
    repo = (settings.github_repo_name or "").strip()
    token = (settings.github_token or "").strip()
    review_repo = Path(ws.workspace_path) / "git_review"
    remote_url = f"https://x-access-token:{token}@github.com/{owner}/{repo}.git"

    # Push isolated fix branch without exposing token in logs/DB
    push_proc = subprocess.run(
        ["git", "push", remote_url, f"HEAD:refs/heads/{review.git_branch}"],
        cwd=str(review_repo),
        capture_output=True,
        text=True,
        shell=False,
        check=False,
    )
    if push_proc.returncode != 0:
        sanitized_err = push_proc.stderr.replace(token, "[REDACTED]")
        review.integration_status = "pr_failed"
        review.failure_details = f"Git push failed: {sanitized_err.strip()}"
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
