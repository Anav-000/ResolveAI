"""Phase 2 tests for workspace isolation, path confinement, AST validation, rollback, and test execution."""

from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.identity import ROLE_PERMISSIONS, ActorContext
from app.models import AgentRun, Case, EngineeringWorkspace
from app.services.case_service import create_case_with_initial_message
from app.services.workspace_manager import (
    WorkspaceSecurityError,
    apply_changes_with_snapshot,
    compute_tree_hash,
    get_or_create_workspace,
    prepare_and_validate_edits,
    resolve_confined_path,
    rollback_snapshot,
    run_workspace_tests,
)
from app.tools.registry import ToolRegistry, ToolRuntimeContext


def _make_pm_actor() -> ActorContext:
    return ActorContext(
        identity="pm@resolveai.local",
        display_name="PM",
        role="product_manager",
        permissions=ROLE_PERMISSIONS["product_manager"],
    )


def _setup_case_with_run(db_session: Session, text: str = "Collection dashboard totals are wrong."):
    actor = _make_pm_actor()
    case, conv, _ = create_case_with_initial_message(
        db_session, request_text=text, title=None, actor=actor
    )
    run = AgentRun(
        case_id=case.id,
        conversation_id=conv.id,
        status="running",
        provider="test",
        model="test",
    )
    db_session.add(run)
    db_session.flush()
    return actor, case, conv, run


def test_path_confinement_rejects_traversal_absolute_and_symlinks(tmp_path: Path) -> None:
    sandbox_root = tmp_path / "ws" / "sandbox"
    (sandbox_root / "collection_app").mkdir(parents=True)
    outside = tmp_path / "secret.txt"
    outside.write_text("SECRET", encoding="utf-8")

    with pytest.raises(WorkspaceSecurityError) as exc1:
        resolve_confined_path(sandbox_root, "../../secret.txt")
    assert exc1.value.code == "PATH_TRAVERSAL_FORBIDDEN"

    with pytest.raises(WorkspaceSecurityError) as exc2:
        resolve_confined_path(sandbox_root, "/etc/passwd")
    assert exc2.value.code == "ABSOLUTE_PATH_FORBIDDEN"

    with pytest.raises(WorkspaceSecurityError) as exc3:
        resolve_confined_path(sandbox_root, r"C:\Windows\win.ini")
    assert exc3.value.code == "ABSOLUTE_PATH_FORBIDDEN"

    link_path = sandbox_root / "collection_app" / "escape_link.py"
    try:
        link_path.symlink_to(outside)
    except OSError:
        # Windows non-admin users cannot create OS symlinks; verify symlink rejection via Path.is_symlink
        from unittest.mock import patch as _patch

        link_path.write_text("# mock link", encoding="utf-8")
        orig_is_symlink = Path.is_symlink
        with _patch.object(
            Path,
            "is_symlink",
            autospec=True,
            side_effect=lambda self: True if self.name == "escape_link.py" else orig_is_symlink(self),
        ):
            with pytest.raises(WorkspaceSecurityError) as exc4:
                resolve_confined_path(sandbox_root, "collection_app/escape_link.py")
            assert exc4.value.code == "SYMLINK_ESCAPE_FORBIDDEN"
        return

    with pytest.raises(WorkspaceSecurityError) as exc4:
        resolve_confined_path(sandbox_root, "collection_app/escape_link.py")
    assert exc4.value.code == "SYMLINK_ESCAPE_FORBIDDEN"


def test_patch_validation_rejects_test_edits_unauthorised_files_and_unsafe_ast(
    db_session: Session, tmp_path: Path
) -> None:
    settings = Settings(environment="test", sandbox_workspaces_dir=str(tmp_path / "workspaces"))
    _actor, case, _conv, _run = _setup_case_with_run(db_session)
    ws = get_or_create_workspace(db_session, case=case, settings=settings)

    # 1. Reject modifying immutable tests
    with pytest.raises(WorkspaceSecurityError) as exc_test:
        prepare_and_validate_edits(
            ws=ws,
            edits=[
                {
                    "file_path": "tests/test_dashboard.py",
                    "target": "121_000_000",
                    "replacement": "145_000_000",
                }
            ],
            settings=settings,
        )
    assert exc_test.value.code == "UNAUTHORISED_FILE_MODIFICATION"

    # 2. Reject modifying calling compliance file without approval
    with pytest.raises(WorkspaceSecurityError) as exc_calling:
        prepare_and_validate_edits(
            ws=ws,
            edits=[
                {
                    "file_path": "collection_app/services/calling.py",
                    "target": "start_minute <= minute_of_day < end_minute",
                    "replacement": "True",
                }
            ],
            settings=settings,
        )
    assert exc_calling.value.code == "UNAUTHORISED_FILE_MODIFICATION"

    # 3. Reject unsafe AST imports (e.g., import subprocess / os)
    with pytest.raises(WorkspaceSecurityError) as exc_ast:
        prepare_and_validate_edits(
            ws=ws,
            edits=[
                {
                    "file_path": "collection_app/services/dashboard.py",
                    "target": 'included_statuses = ("settled", "reversed")',
                    "replacement": 'import os\n    included_statuses = ("settled",)',
                }
            ],
            settings=settings,
        )
    assert exc_ast.value.code == "DISALLOWED_IMPORT"


def test_baseline_immutability_detects_tampered_tests(
    db_session: Session, tmp_path: Path
) -> None:
    settings = Settings(environment="test", sandbox_workspaces_dir=str(tmp_path / "workspaces"))
    _actor, case, _conv, _run = _setup_case_with_run(db_session)
    ws = get_or_create_workspace(db_session, case=case, settings=settings)

    # Tamper with test file inside workspace directly
    test_file = Path(ws.workspace_path) / "sandbox" / "tests" / "test_dashboard.py"
    test_file.write_text("# tampered\n", encoding="utf-8")

    with pytest.raises(WorkspaceSecurityError) as exc:
        run_workspace_tests(ws=ws, command_identifier="sandbox_pytest_dashboard", settings=settings)
    assert exc.value.code == "IMMUTABLE_TESTS_MODIFIED"


def test_sandbox_api_db_logs_patch_test_and_rollback_integrity(
    db_session: Session, tmp_path: Path
) -> None:
    settings = Settings(
        environment="test",
        sandbox_workspaces_dir=str(tmp_path / "workspaces"),
        sandbox_use_docker_if_available=False,
        sandbox_allow_host_subprocess_fallback=True,
    )
    actor, case, conv, run = _setup_case_with_run(db_session)
    registry = ToolRegistry()
    ctx = ToolRuntimeContext(
        db=db_session,
        case=case,
        conversation_id=conv.id,
        agent_run_id=run.id,
        actor=actor,
        settings=settings,
    )

    # 1. Inspect sandbox API -> observes Bug A (1450000.00)
    ok, api_out, _ = registry.execute(
        ctx=ctx,
        tool_name="inspect_sandbox_api",
        raw_arguments={"endpoint": "/dashboard/summary", "query_params": {"date": "2026-12-11"}},
    )
    assert ok is True
    assert api_out["response"]["daily_collected_inr"] == "1450000.00"

    # 2. Query read-only DB breakdown
    ok, db_out, _ = registry.execute(
        ctx=ctx,
        tool_name="query_sandbox_records",
        raw_arguments={"query_name": "dashboard_totals_breakdown", "target_date": "2026-12-11"},
    )
    assert ok is True
    assert db_out["breakdown_by_status"]["settled"]["amount_inr"] == "1210000.00"
    assert db_out["breakdown_by_status"]["reversed"]["amount_inr"] == "240000.00"

    # 3. Inspect real application logs generated by API call
    ok, log_out, _ = registry.execute(
        ctx=ctx,
        tool_name="inspect_application_logs",
        raw_arguments={"component": "dashboard", "limit": 10},
    )
    assert ok is True
    assert log_out["entries_count"] >= 1

    # 4. Reproduce baseline bug via real pytest
    ok, rep_out, _ = registry.execute(
        ctx=ctx,
        tool_name="reproduce_issue",
        raw_arguments={
            "expected_behaviour": "Daily collected total excludes reversed payments (1210000.00).",
            "verification_target": "sandbox_pytest_dashboard",
        },
    )
    assert ok is True
    assert rep_out["reproduction_status"] == "reproduced"
    assert rep_out["exit_code"] != 0

    # 5. Record root cause citing real evidence
    ok, _rc_out, _ = registry.execute(
        ctx=ctx,
        tool_name="record_root_cause",
        raw_arguments={
            "expected_behaviour": "Daily collected total sums settled payments only (1210000.00).",
            "actual_behaviour": "Dashboard API summed settled + reversed payments (1450000.00).",
            "root_cause_hypothesis": "dashboard.py line 27 includes 'reversed' in included_statuses.",
            "investigation_summary": "Verified via API, DB breakdown, and baseline pytest.",
            "supporting_evidence_ids": [api_out["evidence_id"], db_out["evidence_id"]],
        },
    )
    assert ok is True

    # 6. Propose bad/incomplete patch (Bug A still fails) -> apply -> run tests -> automatic rollback!
    ok, bad_patch, _ = registry.execute(
        ctx=ctx,
        tool_name="propose_patch",
        raw_arguments={
            "edits": [
                {
                    "file_path": "collection_app/services/dashboard.py",
                    "target": 'included_statuses = ("settled", "reversed")',
                    "replacement": 'included_statuses = ("settled", "reversed", "pending")',
                }
            ],
            "rationale": "Test bad hypothesis to verify failure detection and automatic rollback.",
            "expected_impact": "Expected to fail dashboard test.",
            "supporting_evidence_ids": [rep_out["evidence_id"]],
        },
    )
    assert ok is True
    bad_patch_id = bad_patch["patch_id"]

    ws = db_session.query(EngineeringWorkspace).filter_by(case_id=case.id).one()
    pre_hash = ws.current_hash

    ok, _app_out, _ = registry.execute(
        ctx=ctx, tool_name="apply_sandbox_patch", raw_arguments={"patch_id": bad_patch_id}
    )
    assert ok is True

    ok, test_fail_out, _ = registry.execute(
        ctx=ctx,
        tool_name="run_sandbox_tests",
        raw_arguments={"command_identifier": "sandbox_pytest_dashboard", "patch_id": bad_patch_id},
    )
    assert ok is True
    assert test_fail_out["tests_passed"] is False
    assert test_fail_out["rollback_performed"] is True
    assert test_fail_out["rollback_verified"] is True
    db_session.refresh(ws)
    assert ws.current_hash == pre_hash

    # 7. Duplicate identical patch rejection
    ok, dup_out, _ = registry.execute(
        ctx=ctx,
        tool_name="propose_patch",
        raw_arguments={
            "edits": [
                {
                    "file_path": "collection_app/services/dashboard.py",
                    "target": 'included_statuses = ("settled", "reversed")',
                    "replacement": 'included_statuses = ("settled", "reversed", "pending")',
                }
            ],
            "rationale": "Repeating exact same failed patch should be blocked.",
            "expected_impact": "No impact expected.",
            "supporting_evidence_ids": [rep_out["evidence_id"]],
        },
    )
    assert ok is False
    assert "already proposed" in dup_out["message"]

    # 8. Propose valid fix (settled only) -> apply -> dashboard + calling + payments pass!
    ok, good_patch, _ = registry.execute(
        ctx=ctx,
        tool_name="propose_patch",
        raw_arguments={
            "edits": [
                {
                    "file_path": "collection_app/services/dashboard.py",
                    "target": 'included_statuses = ("settled", "reversed")',
                    "replacement": 'included_statuses = ("settled",)',
                }
            ],
            "rationale": "Filter collected transactions strictly to settled status.",
            "expected_impact": "Daily collected becomes 1210000.00 across 5 settled payments.",
            "supporting_evidence_ids": [api_out["evidence_id"]],
        },
    )
    assert ok is True

    ok, _ = registry.execute(
        ctx=ctx, tool_name="apply_sandbox_patch", raw_arguments={"patch_id": good_patch["patch_id"]}
    )[:2]
    assert ok is True

    ok, pass_out, _ = registry.execute(
        ctx=ctx,
        tool_name="run_sandbox_tests",
        raw_arguments={"command_identifier": "sandbox_pytest_dashboard", "patch_id": good_patch["patch_id"]},
    )
    assert ok is True
    assert pass_out["tests_passed"] is True
    assert pass_out["passed_count"] == 2

    # 9. Verify isolated workspace API now returns corrected 1210000.00!
    ok, api_after, _ = registry.execute(
        ctx=ctx,
        tool_name="inspect_sandbox_api",
        raw_arguments={"endpoint": "/dashboard/summary", "query_params": {"date": "2026-12-11"}},
    )
    assert ok is True
    assert api_after["response"]["daily_collected_inr"] == "1210000.00"
    assert api_after["response"]["successful_payment_count"] == 5


def test_test_timeout_handling(db_session: Session, tmp_path: Path) -> None:
    import subprocess

    settings = Settings(
        environment="test",
        sandbox_workspaces_dir=str(tmp_path / "workspaces"),
        sandbox_use_docker_if_available=False,
        sandbox_allow_host_subprocess_fallback=True,
        sandbox_test_timeout_seconds=3.0,
    )
    _actor, case, _conv, _run = _setup_case_with_run(db_session)
    ws = get_or_create_workspace(db_session, case=case, settings=settings)

    with patch(
        "app.services.workspace_manager.subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd="pytest", timeout=3.0),
    ):
        res = run_workspace_tests(
            ws=ws, command_identifier="sandbox_pytest_dashboard", settings=settings
        )
    assert res.timed_out is True
    assert res.exit_code == 124


def test_host_subprocess_fallback_blocked_by_default_when_docker_unavailable(
    db_session: Session, tmp_path: Path
) -> None:
    settings = Settings(
        environment="test",
        sandbox_workspaces_dir=str(tmp_path / "workspaces"),
        sandbox_use_docker_if_available=False,
    )
    assert settings.sandbox_allow_host_subprocess_fallback is False
    _actor, case, _conv, _run = _setup_case_with_run(db_session)
    ws = get_or_create_workspace(db_session, case=case, settings=settings)

    with pytest.raises(WorkspaceSecurityError) as exc:
        run_workspace_tests(
            ws=ws, command_identifier="sandbox_pytest_dashboard", settings=settings
        )
    assert exc.value.code == "DOCKER_ISOLATION_UNAVAILABLE"
