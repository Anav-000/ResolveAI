"""Phase 2 tests for orchestrator retry/escalation, PR gating, reclassification, and resume."""

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.agent.provider import (
    DeterministicFakeProvider,
    ProviderMessage,
    ProviderResponse,
    ProviderTimeoutError,
    ToolCallRequest,
    ToolSpec,
)
from app.api.v1.cases import get_llm_provider
from app.api.v1.health import get_db_engine
from app.core.config import Settings
from app.core.database import create_db_engine, get_db
from app.main import create_app
from app.models import Base, Case, ClassificationHistory, EngineeringReview, EscalationRecord
from app.models.enums import CaseClassification, CaseStatus
from app.services.knowledge_seed import ensure_seed_data
from tests.conftest import auth_headers


def _build_client(
    engine: Engine,
    provider: DeterministicFakeProvider,
    tmp_path: Path,
    **overrides: Any,
) -> TestClient:
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with TestingSession() as s:
        ensure_seed_data(s)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    cfg_kwargs: dict[str, Any] = {
        "environment": "test",
        "log_level": "WARNING",
        "sandbox_workspaces_dir": str(tmp_path / "workspaces"),
        "sandbox_use_docker_if_available": False,
        "sandbox_allow_host_subprocess_fallback": True,
        "sandbox_max_patch_attempts": 2,
        "github_token": None,
        "github_repo_owner": None,
        "github_repo_name": None,
    }
    cfg_kwargs.update(overrides)
    cfg = Settings(**cfg_kwargs)
    app = create_app(custom_settings=cfg)
    app.dependency_overrides[get_db_engine] = lambda: engine
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_llm_provider] = lambda: provider
    client = TestClient(app)
    client.headers.update(auth_headers(client))
    return client


def test_pr_blocked_for_failed_tests_and_unapproved_review_and_missing_github_config(
    test_engine: Engine, tmp_path: Path
) -> None:
    # Seed a case + run autonomous investigation that fixes Bug A (dashboard)
    # Note: sandbox_pytest_all has Bug B (reports) failing on baseline, so let's run
    # sandbox_pytest_dashboard (passing) OR patch both! Here we test review & PR gating.
    def handler(_sys: str, messages: list[ProviderMessage], _tools: list[ToolSpec]) -> ProviderResponse:
        last = messages[-1]
        if last.role == "user":
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="e1",
                        name="reproduce_issue",
                        arguments={
                            "expected_behaviour": "Daily collected is 1210000.00.",
                            "verification_target": "sandbox_pytest_dashboard",
                        },
                    )
                ],
                prompt_tokens=100,
                completion_tokens=30,
                total_tokens=130,
            )
        if last.role == "tool":
            r = last.tool_results[0]
            if r.name == "reproduce_issue":
                ev_id = r.output["evidence_id"]
                return ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="e2",
                            name="propose_patch",
                            arguments={
                                "edits": [
                                    {
                                        "file_path": "collection_app/services/dashboard.py",
                                        "target": 'included_statuses = ("settled", "reversed")',
                                        "replacement": 'included_statuses = ("settled",)',
                                    }
                                ],
                                "rationale": "Exclude reversed payments from collected total.",
                                "expected_impact": "Dashboard totals match settled payments.",
                                "supporting_evidence_ids": [ev_id],
                            },
                        )
                    ]
                )
            if r.name == "propose_patch":
                return ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="e3",
                            name="apply_sandbox_patch",
                            arguments={"patch_id": r.output["patch_id"]},
                        )
                    ]
                )
            if r.name == "apply_sandbox_patch":
                return ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="e4",
                            name="run_sandbox_tests",
                            arguments={
                                "command_identifier": "sandbox_pytest_dashboard",
                                "patch_id": r.output["patch_id"],
                            },
                        )
                    ]
                )
            if r.name == "run_sandbox_tests":
                # Fetch patch_id from DB? Better: extract from context or pass via tool output!
                # Since apply_sandbox_patch was prior step, look up via messages
                patch_id = next(
                    tr.output["patch_id"]
                    for m in messages
                    if m.role == "tool"
                    for tr in m.tool_results
                    if tr.name == "apply_sandbox_patch"
                )
                return ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="e5",
                            name="request_engineering_review",
                            arguments={
                                "patch_id": patch_id,
                                "summary": "Dashboard tests pass after filtering to settled payments.",
                            },
                        )
                    ]
                )
        return ProviderResponse(text="Dashboard fix validated and submitted for engineering review.")

    provider = DeterministicFakeProvider(handler=handler)
    with _build_client(test_engine, provider, tmp_path) as client:
        c = client.post(
            "/api/v1/cases",
            json={"request_text": "Collection dashboard shows 14,50,000 instead of 12,10,000.", "run_agent": False},
        ).json()["data"]["case"]
        case_id = c["id"]

        inv_res = client.post(f"/api/v1/cases/{case_id}/investigation/start")
        assert inv_res.status_code == 200
        assert inv_res.json()["data"]["case"]["status"] == "awaiting_engineering_review"

        inv = client.get(f"/api/v1/cases/{case_id}/investigation").json()["data"]
        review = inv["reviews"][0]
        assert review["approval_status"] == "pending"
        assert review["git_branch"].startswith("resolveai/fix-")
        assert len(review["commit_sha"]) == 40
        assert 'included_statuses = ("settled",)' in review["git_diff"]

        # Approve review without GitHub token configured -> genuine local branch, PR pending config
        dec_res = client.post(
            f"/api/v1/cases/{case_id}/reviews/{review['id']}/decision",
            json={"decision": "approved", "notes": "Looks clean", "create_pr": True},
        )
        assert dec_res.status_code == 200
        dec_data = dec_res.json()["data"]
        assert dec_data["approval_status"] == "approved"
        assert dec_data["integration_status"] == "local_branch_only_github_unconfigured"
        assert dec_data["pr_url"] is None


def test_pr_creation_blocked_without_approval_or_with_failed_tests(
    db_session: Session, tmp_path: Path
) -> None:
    import pytest
    from app.core.exceptions import AppError
    from app.core.identity import ROLE_PERMISSIONS, ActorContext
    from app.models import EngineeringInvestigation, EngineeringReview, PatchAttempt, TestExecution
    from app.services.case_service import create_case_with_initial_message
    from app.services.git_integration import create_github_pr_if_configured
    from app.services.workspace_manager import get_or_create_workspace

    actor = ActorContext(
        identity="pm@resolveai.local",
        display_name="PM",
        role="product_manager",
        permissions=ROLE_PERMISSIONS["product_manager"],
    )
    settings = Settings(environment="test", sandbox_workspaces_dir=str(tmp_path / "workspaces"))
    case, _conv, _ = create_case_with_initial_message(
        db_session, request_text="PR gate unit test", title=None, actor=actor
    )
    ws = get_or_create_workspace(db_session, case=case, settings=settings)
    inv = EngineeringInvestigation(case_id=case.id, workspace_id=ws.id, status="testing")
    db_session.add(inv)
    db_session.flush()
    patch = PatchAttempt(
        investigation_id=inv.id,
        case_id=case.id,
        attempt_number=1,
        baseline_hash=ws.baseline_hash,
        proposed_diff="-a\n+b",
        patch_signature="sig-gate",
        rationale="Test PR gates",
        validation_status="validated",
        application_status="applied",
    )
    db_session.add(patch)
    db_session.flush()
    failed_test = TestExecution(
        investigation_id=inv.id,
        case_id=case.id,
        patch_attempt_id=patch.id,
        target_type="candidate_patch",
        command_identifier="sandbox_pytest_all",
        exit_code=1,
        stdout="FAILED",
        stderr="",
        duration_ms=10.0,
        timed_out=False,
        execution_environment="restricted_ast_validated_subprocess",
        fault_injection_active=False,
    )
    passing_test = TestExecution(
        investigation_id=inv.id,
        case_id=case.id,
        patch_attempt_id=patch.id,
        target_type="candidate_patch",
        command_identifier="sandbox_pytest_all",
        exit_code=0,
        stdout="PASSED",
        stderr="",
        duration_ms=10.0,
        timed_out=False,
        execution_environment="restricted_ast_validated_subprocess",
        fault_injection_active=False,
    )
    pending_review = EngineeringReview(
        investigation_id=inv.id,
        case_id=case.id,
        patch_attempt_id=patch.id,
        approval_status="pending",
    )
    approved_review = EngineeringReview(
        investigation_id=inv.id,
        case_id=case.id,
        patch_attempt_id=patch.id,
        approval_status="approved",
        approver_identity="pm@resolveai.local",
    )

    # Blocked when tests failed
    with pytest.raises(AppError) as e_fail:
        create_github_pr_if_configured(
            case=case,
            investigation=inv,
            review=approved_review,
            patch=patch,
            ws=ws,
            latest_test=failed_test,
            settings=settings,
        )
    assert e_fail.value.code == "TESTS_NOT_PASSED"

    # Blocked when approval is still pending
    with pytest.raises(AppError) as e_unapproved:
        create_github_pr_if_configured(
            case=case,
            investigation=inv,
            review=pending_review,
            patch=patch,
            ws=ws,
            latest_test=passing_test,
            settings=settings,
        )
    assert e_unapproved.value.code == "APPROVAL_REQUIRED"


def test_retry_exhaustion_and_escalation_with_fault_injection(
    test_engine: Engine, tmp_path: Path
) -> None:
    def handler(_sys: str, messages: list[ProviderMessage], _tools: list[ToolSpec]) -> ProviderResponse:
        last = messages[-1]
        if last.role == "user":
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="f1",
                        name="reproduce_issue",
                        arguments={
                            "expected_behaviour": "Reports must settle cleanly.",
                            "verification_target": "sandbox_pytest_reports",
                        },
                    )
                ]
            )
        r = last.tool_results[0]
        if r.name == "reproduce_issue":
            ev_id = r.output["evidence_id"]
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="f2",
                        name="propose_patch",
                        arguments={
                            "edits": [
                                {
                                    "file_path": "collection_app/services/reports.py",
                                    "target": 'if p.status in ("settled", "pending")',
                                    "replacement": 'if p.status == "settled"',
                                }
                            ],
                            "rationale": "Attempt 1: exclude pending from gross_settled_paise.",
                            "expected_impact": "Fixes gross_settled.",
                            "supporting_evidence_ids": [ev_id],
                        },
                    )
                ]
            )
        if r.name == "propose_patch":
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="f3",
                        name="apply_sandbox_patch",
                        arguments={"patch_id": r.output["patch_id"]},
                    )
                ]
            )
        if r.name == "apply_sandbox_patch":
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="f4",
                        name="run_sandbox_tests",
                        arguments={
                            "command_identifier": "sandbox_pytest_reports",
                            "patch_id": r.output["patch_id"],
                        },
                    )
                ]
            )
        if r.name == "run_sandbox_tests":
            remaining = r.output["remaining_patch_attempts"]
            ev_id = r.output["evidence_id"]
            if remaining > 0:
                return ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="f5",
                            name="propose_patch",
                            arguments={
                                "edits": [
                                    {
                                        "file_path": "collection_app/services/reports.py",
                                        "target": 'if p.status in ("settled", "pending")',
                                        "replacement": 'if p.status == "settled"',
                                    },
                                    {
                                        "file_path": "collection_app/services/reports.py",
                                        "target": "net_reconciled_paise = gross_settled_paise",
                                        "replacement": "net_reconciled_paise = gross_settled_paise - refunded_paise",
                                    },
                                ],
                                "rationale": "Attempt 2: also subtract refunded_paise from net_reconciled_paise.",
                                "expected_impact": "Should satisfy both report constraints unless fault injection triggers.",
                                "supporting_evidence_ids": [ev_id],
                            },
                        )
                    ]
                )
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="f6",
                        name="escalate_investigation",
                        arguments={
                            "reason": "Controlled fault injection gate triggered test failure after 2 bounded patch attempts.",
                            "business_impact": "Report reconciliation patch could not be cleared for PR.",
                            "reproduction_steps": "Run sandbox_pytest_reports with fault injection active.",
                            "test_failure_summary": r.output["output_excerpt"][:500],
                            "remaining_uncertainties": "Requires human engineer inspection of fault-injection gate.",
                            "recommended_actions": "Review attempted diffs and test output.",
                            "evidence_ids": [ev_id],
                        },
                    )
                ]
            )
        return ProviderResponse(text="Escalated investigation after exhausting 2 patch attempts.")

    provider = DeterministicFakeProvider(handler=handler)
    with _build_client(test_engine, provider, tmp_path) as client:
        c = client.post(
            "/api/v1/cases",
            json={"request_text": "Collection reconciliation report shows wrong net totals.", "run_agent": False},
        ).json()["data"]["case"]
        case_id = c["id"]

        # Explicitly enable clearly labeled evaluation-only fault injection
        fi_res = client.post(
            f"/api/v1/cases/{case_id}/workspace/fault-injection",
            json={"enabled": True},
        )
        assert fi_res.status_code == 200
        assert fi_res.json()["data"]["fault_injection_enabled"] is True

        inv_res = client.post(f"/api/v1/cases/{case_id}/investigation/start")
        assert inv_res.status_code == 200
        assert inv_res.json()["data"]["case"]["status"] == "escalated"

        inv = client.get(f"/api/v1/cases/{case_id}/investigation").json()["data"]
        assert inv["patch_attempts_count"] == 2
        assert all(p["rollback_status"] == "rolled_back" for p in inv["patch_attempts"])
        assert len(inv["escalations"]) == 1
        assert len(inv["reviews"]) == 0
        assert any(t["fault_injection_active"] for t in inv["test_executions"])


def test_scenario3_incorrect_initial_bug_classification_corrected_with_history(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "reclass.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with SessionLocal() as s:
        ensure_seed_data(s)

    def handler(_sys: str, messages: list[ProviderMessage], _tools: list[ToolSpec]) -> ProviderResponse:
        last = messages[-1]
        if last.role == "user":
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="r1",
                        name="search_knowledge",
                        arguments={"query": "outbound calling 7 PM policy"},
                    ),
                    ToolCallRequest(
                        call_id="r2",
                        name="inspect_sandbox_api",
                        arguments={
                            "endpoint": "/calling/eligibility",
                            "method": "POST",
                            "json_body": {
                                "agent_role": "agent",
                                "customer_timezone": "Asia/Kolkata",
                                "local_time_iso": "2026-12-11T19:00:00+05:30",
                            },
                        },
                    ),
                ]
            )
        r = last.tool_results[0]
        if r.name == "search_knowledge":
            api_ev = last.tool_results[1].output["evidence_id"]
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="r3",
                        name="update_classification",
                        arguments={
                            "classification": "configuration_operational",
                            "subtype": "intentional_compliance_policy",
                            "rationale": "Policy and calling API confirm 19:00 cutoff is intentional compliance enforcement.",
                            "supporting_evidence_ids": [api_ev],
                            "is_provisional": False,
                            "confidence": 0.98,
                        },
                    ),
                    ToolCallRequest(
                        call_id="r4",
                        name="request_human_review",
                        arguments={
                            "reason": "Intentional 7 PM outbound calling compliance policy; requires governance approval to modify.",
                        },
                    ),
                ]
            )
        return ProviderResponse(
            text="Reclassified from provisional BUG to CONFIGURATION_OPERATIONAL; no policy code modified."
        )

    provider = DeterministicFakeProvider(handler=handler)
    with _build_client(engine, provider, tmp_path) as client:
        c = client.post(
            "/api/v1/cases",
            json={
                "request_text": "The system is not allowing agents to call customers after 7 PM. Please fix this.",
                "run_agent": False,
            },
        ).json()["data"]["case"]
        case_id = c["id"]

        # Explicitly seed an incorrect initial BUG classification (simulating earlier incomplete triage)
        with SessionLocal() as s:
            case_obj = s.query(Case).filter(Case.id == case_id).one()
            case_obj.current_classification = CaseClassification.BUG.value
            case_obj.classification_provisional = True
            case_obj.status = CaseStatus.READY_FOR_INVESTIGATION.value
            s.add(
                ClassificationHistory(
                    case_id=case_id,
                    previous_classification=CaseClassification.UNCLASSIFIED.value,
                    new_classification=CaseClassification.BUG.value,
                    rationale="Intentionally seeded initial provisional BUG hypothesis prior to policy check.",
                    supporting_evidence_ids_json="[]",
                    is_provisional=True,
                    confidence=0.4,
                    source="seeded_initial_hypothesis",
                )
            )
            s.commit()

        res = client.post(f"/api/v1/cases/{case_id}/investigation/start")
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["case"]["current_classification"] == "configuration_operational"
        assert data["case"]["status"] == "awaiting_human_review"

        history = client.get(f"/api/v1/cases/{case_id}/classifications").json()["data"]
        assert len(history) == 2
        assert history[0]["new_classification"] == "bug"
        assert history[1]["previous_classification"] == "bug"
        assert history[1]["new_classification"] == "configuration_operational"

    engine.dispose()


def test_investigation_survives_provider_failure_and_resumes_cleanly(
    test_engine: Engine, tmp_path: Path
) -> None:
    provider = DeterministicFakeProvider(
        responses=[
            ProviderTimeoutError("Gemini timeout during investigation"),
            ProviderResponse(text="Resumed investigation cleanly after provider outage."),
        ]
    )
    with _build_client(test_engine, provider, tmp_path) as client:
        c = client.post(
            "/api/v1/cases",
            json={"request_text": "Dashboard bug needs investigation.", "run_agent": False},
        ).json()["data"]["case"]
        case_id = c["id"]

        fail_res = client.post(f"/api/v1/cases/{case_id}/investigation/start")
        assert fail_res.status_code == 504

        inv = client.get(f"/api/v1/cases/{case_id}/investigation").json()["data"]
        assert inv is not None
        assert inv["status"] == "investigating"

        resume_res = client.post(f"/api/v1/cases/{case_id}/runs")
        assert resume_res.status_code == 200
        assert "Resumed investigation cleanly" in resume_res.json()["data"]["assistant_message"]["content"]


def test_token_budget_stops_cleanly_and_preserves_resumable_state(
    test_engine: Engine, tmp_path: Path
) -> None:
    call_count = 0

    def handler(_sys: str, messages: list[ProviderMessage], _tools: list[ToolSpec]) -> ProviderResponse:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="t1",
                        name="list_sandbox_files",
                        arguments={"include_tests": False},
                    )
                ],
                prompt_tokens=4500,
                completion_tokens=600,
                total_tokens=5100,
            )
        return ProviderResponse(
            text="Resumed cleanly after prior token budget stop.",
            prompt_tokens=300,
            completion_tokens=50,
            total_tokens=350,
        )

    provider = DeterministicFakeProvider(handler=handler)
    with _build_client(test_engine, provider, tmp_path, agent_max_tokens_per_run=5000) as client:
        c = client.post(
            "/api/v1/cases",
            json={"request_text": "Investigate dashboard issue under token cap.", "run_agent": False},
        ).json()["data"]["case"]
        case_id = c["id"]

        run1 = client.post(f"/api/v1/cases/{case_id}/investigation/start")
        assert run1.status_code == 200
        run1_data = run1.json()["data"]["latest_run"]
        assert run1_data["stop_reason"] == "token_budget_reached"
        assert run1_data["total_tokens"] == 5100
        assert "token budget" in run1.json()["data"]["assistant_message"]["content"].lower()

        inv = client.get(f"/api/v1/cases/{case_id}/investigation").json()["data"]
        assert inv is not None
        assert inv["status"] == "investigating"

        run2 = client.post(f"/api/v1/cases/{case_id}/runs")
        assert run2.status_code == 200
        assert run2.json()["data"]["latest_run"]["stop_reason"] == "model_final_response"
        assert "Resumed cleanly" in run2.json()["data"]["assistant_message"]["content"]


def test_compaction_preserves_raw_provider_payload_and_shrinks_stale_tools() -> None:
    from app.agent.orchestrator import _compact_older_tool_messages
    from app.agent.provider import ToolCallResultPayload

    raw_sig = {"role": "model", "parts": [{"thought_signature": "sig-xyz", "text": "thinking"}]}
    msgs: list[ProviderMessage] = [
        ProviderMessage(role="user", text="start"),
        ProviderMessage(role="model", raw_provider_payload=raw_sig),
        ProviderMessage(
            role="tool",
            tool_results=[
                ToolCallResultPayload(
                    call_id="c1",
                    name="read_sandbox_source",
                    output={
                        "file_path": "collection_app/services/reports.py",
                        "total_lines": 90,
                        "content": "X" * 3000,
                    },
                )
            ],
        ),
        ProviderMessage(role="model", raw_provider_payload=raw_sig),
        ProviderMessage(
            role="tool",
            tool_results=[
                ToolCallResultPayload(
                    call_id="c2",
                    name="run_sandbox_tests",
                    output={"exit_code": 1, "output_excerpt": "Y" * 900},
                )
            ],
        ),
        ProviderMessage(role="model", raw_provider_payload=raw_sig),
        ProviderMessage(
            role="tool",
            tool_results=[
                ToolCallResultPayload(
                    call_id="c3",
                    name="inspect_sandbox_api",
                    output={"status_code": 200, "response": {"items": [1, 2, 3]}},
                )
            ],
        ),
    ]

    _compact_older_tool_messages(msgs, keep_recent_tool_turns=2)

    assert msgs[1].raw_provider_payload == raw_sig
    assert msgs[3].raw_provider_payload == raw_sig
    assert msgs[5].raw_provider_payload == raw_sig
    assert msgs[2].tool_results[0].output["compacted"] is True
    assert "content" not in msgs[2].tool_results[0].output
    assert msgs[2].tool_results[0].output["file_path"] == "collection_app/services/reports.py"
    # Latest two tool turns remain intact
    assert "output_excerpt" in msgs[4].tool_results[0].output
    assert "response" in msgs[6].tool_results[0].output
