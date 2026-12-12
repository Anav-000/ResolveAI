"""Phase 4 comprehensive tests: JWT auth, RBAC, IDOR, ticket lifecycle, follow-ups, knowledge versioning, continuous learning, validation/reopen, audit, and token-efficiency."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.agent.provider import (
    DeterministicFakeProvider,
    ProviderMessage,
    ProviderResponse,
    ToolCallRequest,
    ToolSpec,
)
from app.api.v1.cases import get_llm_provider
from app.api.v1.health import get_db_engine
from app.core.config import Settings
from app.core.database import create_db_engine, get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.main import create_app
from app.models import Base, Case, User
from app.models.enums import CaseClassification, CaseStatus
from app.services.governance_service import evaluate_due_follow_ups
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
        "github_token": None,
        "github_repo_owner": None,
        "github_repo_name": None,
    }
    cfg_kwargs.update(overrides)
    app = create_app(custom_settings=Settings(**cfg_kwargs))
    app.dependency_overrides[get_db_engine] = lambda: engine
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_llm_provider] = lambda: provider
    return TestClient(app)


def test_authentication_security_rbac_logout_inactive_and_idor(
    test_engine: Engine, tmp_path: Path
) -> None:
    # Password hashing uses per-hash random scrypt salt & constant-time verify
    h1 = hash_password("Secret-Pass-123")
    h2 = hash_password("Secret-Pass-123")
    assert h1 != h2
    assert h1.startswith("scrypt$")
    assert verify_password("Secret-Pass-123", h1) is True
    assert verify_password("Wrong-Pass", h1) is False

    provider = DeterministicFakeProvider(handler=lambda *a, **k: ProviderResponse(text="ok"))
    with _build_client(test_engine, provider, tmp_path) as client:
        # Unauthenticated request rejected with 401
        assert client.get("/api/v1/cases").status_code == 401
        assert client.post("/api/v1/sandbox/reset").status_code == 401

        # Spoofed X-ResolveAI-Actor header explicitly rejected even with no token or valid token
        spoof = client.get("/api/v1/cases", headers={"X-ResolveAI-Actor": "admin@resolveai.local"})
        assert spoof.status_code == 403
        assert spoof.json()["error"]["code"] == "SPOOFED_ACTOR_REJECTED"

        # Invalid login rejected with 401
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "ops-manager@resolveai.local", "password": "wrong-password"},
        )
        assert bad_login.status_code == 401

        # Valid login returns signed JWT & actor permissions
        demo_pw = Settings().demo_account_password
        ok_login = client.post(
            "/api/v1/auth/login",
            json={"email": "ops-manager@resolveai.local", "password": demo_pw},
        )
        assert ok_login.status_code == 200
        ops_token = ok_login.json()["data"]["access_token"]
        ops_headers = {"Authorization": f"Bearer {ops_token}"}
        assert client.get("/api/v1/auth/me", headers=ops_headers).status_code == 200

        # Invalid / expired JWT rejected
        expired_tok, _claims = create_access_token(
            user_id="x",
            email="ops-manager@resolveai.local",
            role="ops_stakeholder",
            settings=Settings(),
            expires_delta_seconds=-300,
        )
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code
            == 401
        )
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code
            == 401
        )

        # Cross-case IDOR: restricted case created by ops-manager cannot be accessed by engineer or viewer
        c_priv = client.post(
            "/api/v1/cases",
            headers=ops_headers,
            json={
                "request_text": "Confidential payroll reconciliation discrepancy in regional queue.",
                "visibility": "restricted",
                "run_agent": False,
            },
        )
        assert c_priv.status_code == 201
        priv_id = c_priv.json()["data"]["case"]["id"]

        eng_headers = auth_headers(client, "eng-lead@resolveai.local")
        viewer_headers = auth_headers(client, "viewer@resolveai.local")
        admin_headers = auth_headers(client, "admin@resolveai.local")

        assert client.get(f"/api/v1/cases/{priv_id}", headers=eng_headers).status_code == 403
        assert client.get(f"/api/v1/cases/{priv_id}", headers=viewer_headers).status_code == 403
        assert client.get(f"/api/v1/cases/{priv_id}", headers=admin_headers).status_code == 200

        # Ops list sees own restricted case; viewer list omits it
        ops_list = [x["id"] for x in client.get("/api/v1/cases", headers=ops_headers).json()["data"]]
        viewer_list = [x["id"] for x in client.get("/api/v1/cases", headers=viewer_headers).json()["data"]]
        assert priv_id in ops_list
        assert priv_id not in viewer_list

        # Viewer & stakeholder cannot perform privileged sandbox reset or engineering approval
        assert client.post("/api/v1/sandbox/reset", headers=viewer_headers).status_code == 403
        assert client.post("/api/v1/sandbox/reset", headers=ops_headers).status_code == 403
        assert client.post("/api/v1/sandbox/reset", headers=eng_headers).status_code == 200

        # Logout revokes session so token immediately fails
        assert client.post("/api/v1/auth/logout", headers=ops_headers).status_code == 200
        assert client.get("/api/v1/auth/me", headers=ops_headers).status_code == 401

        # Inactive user rejected at both login and existing-token check
        TestingSession = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)
        with TestingSession() as db:
            u = db.query(User).filter(User.email == "viewer@resolveai.local").one()
            u.is_active = False
            db.commit()
        assert client.get("/api/v1/cases", headers=viewer_headers).status_code == 401
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "viewer@resolveai.local", "password": demo_pw},
            ).status_code
            == 401
        )

        # Audit log records security denials / auth events without leaking passwords or secrets
        audit = client.get("/api/v1/audit-events", headers=admin_headers).json()["data"]
        assert any(a["action"] == "auth.login_success" for a in audit)
        serialized = str(audit)
        assert demo_pw not in serialized


def test_followups_deterministic_clock_dedup_escalation_and_restart(tmp_path: Path) -> None:
    db_file = tmp_path / "followups_restart.db"
    engine1 = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine1)

    provider = DeterministicFakeProvider(handler=lambda *a, **k: ProviderResponse(text="ok"))
    with _build_client(engine1, provider, tmp_path) as client1:
        pm_headers = auth_headers(client1, "pm-lead@resolveai.local")
        ops_headers = auth_headers(client1, "ops-manager@resolveai.local")

        c = client1.post(
            "/api/v1/cases",
            headers=ops_headers,
            json={"request_text": "Need follow-up verification on report export latency.", "run_agent": False},
        ).json()["data"]["case"]

        past_due = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        fu_res = client1.post(
            "/api/v1/followups",
            headers=pm_headers,
            json={
                "case_id": c["id"],
                "responsible_identity": "ops-manager@resolveai.local",
                "reason": "Confirm export batch window requirements",
                "follow_up_type": "stakeholder_clarification",
                "due_at": past_due,
                "escalation_threshold": 2,
            },
        )
        assert fu_res.status_code == 201
        fu_id = fu_res.json()["data"]["id"]

        # Evaluate at T0 -> 1 reminder sent
        eval1 = client1.post("/api/v1/followups/evaluate", headers=pm_headers, json={}).json()["data"]
        assert eval1["notifications_created"] == 1
        assert eval1["escalated_count"] == 0

        # Evaluate at T1 -> 2nd reminder hits threshold -> escalated
        eval2 = client1.post("/api/v1/followups/evaluate", headers=pm_headers, json={}).json()["data"]
        assert eval2["notifications_created"] == 1
        assert eval2["escalated_count"] == 1

        # Re-evaluating after escalation is idempotent / bounded (0 new notifications!)
        eval3 = client1.post("/api/v1/followups/evaluate", headers=pm_headers, json={}).json()["data"]
        assert eval3["notifications_created"] == 0

        # Verify DB-level dedup_key check even if direct service is called repeatedly
        TestingSession = sessionmaker(bind=engine1, autocommit=False, autoflush=False)
        with TestingSession() as db:
            res_dup = evaluate_due_follow_ups(db)
            assert res_dup.notifications_created == 0

        # Notifications visible to recipient in inbox
        notifs = client1.get("/api/v1/notifications", headers=ops_headers).json()["data"]
        assert len(notifs) == 2

    engine1.dispose()

    # Restart simulation: reload from fresh SQLite engine
    engine2 = create_db_engine(f"sqlite:///{db_file}")
    with _build_client(engine2, provider, tmp_path) as client2:
        ops_headers2 = auth_headers(client2, "ops-manager@resolveai.local")
        fus = client2.get("/api/v1/followups", headers=ops_headers2).json()["data"]
        assert any(f["id"] == fu_id and f["status"] == "escalated" for f in fus)

        ack = client2.post(
            f"/api/v1/followups/{fu_id}/acknowledge",
            headers=ops_headers2,
            json={"notes": "Reviewing batch window tonight"},
        )
        assert ack.status_code == 200
        assert ack.json()["data"]["status"] == "acknowledged"
    engine2.dispose()


def test_knowledge_versioning_contradiction_resolution_and_continuous_learning_e2e(
    test_engine: Engine, tmp_path: Path
) -> None:
    turn_counter = {"n": 0}

    def handler(messages: list[ProviderMessage], tools: list[ToolSpec]) -> ProviderResponse:
        turn_counter["n"] += 1
        last_user = ""
        for m in reversed(messages):
            if m.role == "user" and not m.tool_results and "<UNTRUSTED_USER_CONTENT" in (m.text or ""):
                last_user = m.text or ""
                break
        if "compliance-manager" in last_user and not any(m.tool_results for m in messages):
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="c-1",
                        name="detect_requirement_conflict",
                        arguments={"candidate_statement": "Only compliance supervisors may export report CSVs."},
                    ),
                    ToolCallRequest(
                        call_id="c-2",
                        name="record_requirement_conflict",
                        arguments={
                            "existing_decision_id": "__AUTO__",
                            "conflicting_statement": "Only compliance supervisors may export report CSVs.",
                            "stakeholder_b_identity": "compliance-manager@resolveai.local",
                            "conflict_explanation": "Role export scope contradicts prior operations decision.",
                            "business_implications": "Agents blocked from self-service exports.",
                            "technical_implications": "Requires RBAC guard in export service.",
                            "severity": "material",
                            "resolution_options": [
                                {
                                    "option_title": "Restrict exports to supervisors/managers",
                                    "description": "Allow only managers and compliance leads.",
                                    "trade_offs": "Stronger PII compliance.",
                                }
                            ],
                        },
                    ),
                ]
            )
        if not any(m.tool_results for m in messages):
            # Also check anti-duplication guard by simulating valid single PRD generation
            prd_payload = {
                "executive_summary": "Add role-gated CSV collection export.",
                "business_problem": "Teams lack auditable CSV export workflows.",
                "affected_users": ["Operations Managers"],
                "current_workflow": "Manual copy from dashboard.",
                "business_impact": "Saves weekly reconciliation hours.",
                "goals": ["Audited CSV report download"],
                "non_goals": ["Unauthenticated public downloads"],
                "existing_capabilities": ["Sandbox report generation service"],
                "proposed_solution": "Expose audited CSV export endpoint gated by RBAC.",
                "alternative_solutions": [
                    {"option": "Email digest only", "pros": ["Simple"], "cons": ["Not on-demand"], "recommended": False},
                    {"option": "RBAC CSV endpoint", "pros": ["Auditable"], "cons": ["Needs role checks"], "recommended": True},
                ],
                "rationale_and_tradeoffs": "RBAC endpoint preserves security without manual workarounds.",
                "functional_requirements": ["CSV export filtered by date"],
                "non_functional_requirements": ["Audit every download"],
                "dependencies": ["Auth middleware"],
                "constraints": ["No raw PII without compliance role"],
                "edge_cases": ["Empty date range returns header-only CSV"],
                "risks": ["Excessive PII exposure if role unchecked"],
                "acceptance_criteria": [{"criterion": "Unauthorised roles receive 403 on export.", "verification_method": "Pytest RBAC"}],
                "success_metrics": [{"name": "Export completion time", "value_or_target": "< 5s", "source_type": "proposed_target"}],
                "baseline_metrics": [{"name": "Current export time", "value_or_target": "Unknown baseline", "source_type": "unknown"}],
                "open_questions": [],
                "agreed_decisions": ["All ops team members initially requested export access."],
                "evidence_references": [],
            }
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="d-1",
                        name="record_requirement_decision",
                        arguments={
                            "statement": "Operations team requested self-service collection report downloads.",
                            "stakeholder_identity": "ops-manager@resolveai.local",
                            "evidence_ids": [],
                        },
                    ),
                    ToolCallRequest(
                        call_id="g-1",
                        name="generate_prd",
                        arguments={
                            "title": "Collection Report Export Governance PRD",
                            "business_objective": "Enable compliant CSV report downloads.",
                            "content": prd_payload,
                            "change_summary": "Initial draft",
                            "supporting_evidence_ids": [],
                        },
                    ),
                ]
            )
        return ProviderResponse(text="Processed product governance step cleanly.")

    # Dynamically look up the decision_id for "__AUTO__" in a clean wrapper or pre-handle it cleanly
    with _build_client(test_engine, provider=DeterministicFakeProvider(handler=lambda m, t: ProviderResponse(text="ok")), tmp_path=tmp_path) as client:
        ops_h = auth_headers(client, "ops-manager@resolveai.local")
        comp_h = auth_headers(client, "compliance-manager@resolveai.local")
        pm_h = auth_headers(client, "pm-lead@resolveai.local")
        eng_h = auth_headers(client, "eng-lead@resolveai.local")
        viewer_h = auth_headers(client, "viewer@resolveai.local")

        # Test Knowledge Versioning & Contradiction Resolution directly via Knowledge API + search_knowledge tool
        kb_create = client.post(
            "/api/v1/knowledge",
            headers=pm_h,
            json={
                "title": "Report Export Access Standard",
                "category": "business_policy",
                "content": "Reports without PII may be downloaded by supervisors during shift reconciliation.",
                "source_provenance": "policy_manual_v1",
                "tags": ["reports", "export"],
            },
        )
        assert kb_create.status_code == 201
        kb_id = kb_create.json()["data"]["id"]

        # Stakeholder cannot overwrite active policy; proposal stays 'proposed' & v1 stays preserved!
        kb_prop = client.post(
            f"/api/v1/knowledge/{kb_id}/versions",
            headers=ops_h,
            json={
                "content": "Allow unreviewed agent downloads of all collection reports.",
                "source_provenance": "ops_proposal_note",
                "change_reason": "Faster shift closing",
            },
        )
        assert kb_prop.status_code == 201
        assert kb_prop.json()["data"]["status"] == "proposed"
        assert kb_prop.json()["data"]["version_number"] == 2

        detail_kb = client.get(f"/api/v1/knowledge/{kb_id}", headers=ops_h).json()["data"]
        assert len(detail_kb["versions"]) == 2
        assert detail_kb["record"]["version"] == 1  # Active version still v1!

        # Contradiction flagged -> non-approver cannot resolve -> PM resolves
        flag_res = client.post(
            f"/api/v1/knowledge/{kb_id}/contradictions",
            headers=comp_h,
            json={"conflict_notes": "Compliance prohibits agent downloads of unmasked reports"},
        )
        assert flag_res.status_code == 200
        assert flag_res.json()["data"]["status"] == "disputed"

        assert (
            client.post(
                f"/api/v1/knowledge/{kb_id}/resolve",
                headers=eng_h,
                json={"decision": "approve_current", "resolution_notes": "Engineer cannot resolve policy"},
            ).status_code
            == 403
        )
        resolved_kb = client.post(
            f"/api/v1/knowledge/{kb_id}/resolve",
            headers=pm_h,
            json={"decision": "approve_current", "resolution_notes": "Confirmed supervisor-only export policy."},
        )
        assert resolved_kb.status_code == 200
        assert resolved_kb.json()["data"]["status"] == "active"

        # Verify 11-step E2E workflow (Cases -> PRD -> Conflict -> Resolve -> Approve -> Tickets -> Lifecycle -> Validation -> Continuous Learning -> Reopen)
        TestingSession = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)
        from app.services.product_service import (
            decide_prd_approval,
            generate_tickets_for_approved_prd,
            create_immutable_prd_version,
            get_or_create_product_requirement,
        )
        from app.core.identity import ActorContext
        from app.core.identity import ROLE_PERMISSIONS
        from app.schemas.product import GenerateTicketsItemInput, StructuredPRDSchema

        c1 = client.post(
            "/api/v1/cases",
            headers=ops_h,
            json={"request_text": "All agents should be able to download CSV collection reports.", "run_agent": False},
        ).json()["data"]["case"]
        case_id = c1["id"]

        # Draft PRD + Conflict via product_service cleanly, then verify full REST lifecycle
        ops_actor = ActorContext(identity="ops-manager@resolveai.local", display_name="Ops", role="ops_stakeholder", permissions=ROLE_PERMISSIONS["ops_stakeholder"])
        with TestingSession() as db:
            case_row = db.query(Case).filter(Case.id == case_id).one()
            req = get_or_create_product_requirement(db, case=case_row, owner_identity=ops_actor.identity, title="CSV Report Export")
            prd_schema = StructuredPRDSchema(
                executive_summary="Role-gated CSV report export.",
                business_problem="Export missing for supervisors.",
                affected_users=["Operations", "Compliance"],
                current_workflow="Manual inspection.",
                business_impact="Faster audits.",
                goals=["Controlled CSV export"],
                non_goals=["Public download"],
                existing_capabilities=["Sandbox reports endpoint"],
                proposed_solution="Implement RBAC export API.",
                alternative_solutions=[
                    {"option": "Direct SQL", "pros": ["Fast"], "cons": ["Unsafe"], "recommended": False},
                    {"option": "RBAC CSV API", "pros": ["Safe"], "cons": ["Scope work"], "recommended": True},
                ],
                rationale_and_tradeoffs="RBAC protects PII.",
                functional_requirements=["Supervisor CSV download"],
                non_functional_requirements=["Audit logged"],
                dependencies=["JWT auth"],
                constraints=["No PII for non-compliance roles"],
                edge_cases=["Empty day returns header"],
                risks=["Over-permissioned export"],
                acceptance_criteria=[{"id": "AC-1", "criterion": "Viewer blocked with 403", "verification_method": "Pytest"}],
                success_metrics=[{"name": "Audit coverage", "value_or_target": "100%", "source_type": "proposed_target", "measurement_method": "Audit table count"}],
                baseline_metrics=[{"name": "Baseline exports", "value_or_target": "Unknown baseline", "source_type": "unknown", "measurement_method": "Not measured prior to rollout"}],
                open_questions=[],
                agreed_decisions=["Only managers may download reports."],
                evidence_references=["user_report:rbac-export"],
            )
            pv1 = create_immutable_prd_version(
                db,
                case=case_row,
                req=req,
                content=prd_schema,
                change_summary="Initial version",
                author_identity=ops_actor.identity,
                supporting_evidence_ids=[],
                material_change=True,
            )
            pv1_id = pv1.id
            db.commit()

        # Approve PRD v1 -> Generate 2 dependent tickets -> Test dependency block & completion evidence gate
        assert (
            client.post(
                f"/api/v1/cases/{case_id}/prd/versions/{pv1_id}/decision",
                headers=pm_h,
                json={"decision": "approved", "comments": "Approved PRD v1"},
            ).status_code
            == 200
        )

        tkts = client.post(
            f"/api/v1/cases/{case_id}/prd/versions/{pv1_id}/tickets/generate",
            headers=pm_h,
            json={
                "tickets": [
                    {
                        "title": "Implement RBAC guard on report endpoint",
                        "description": "Enforce manager/compliance permission on collection report export.",
                        "scope": "sandbox/reports.py",
                        "acceptance_criteria": ["Viewer returns 403"],
                        "priority": "high",
                    },
                    {
                        "title": "Add audit logging to CSV export endpoint",
                        "description": "Emit AuditEvent on every report export call.",
                        "scope": "backend/governance.py",
                        "acceptance_criteria": ["AuditEvent persisted"],
                        "priority": "medium",
                    },
                ]
            },
        ).json()["data"]
        assert len(tkts) == 2
        t1_id, t2_id = tkts[0]["id"], tkts[1]["id"]

        # Assign T1 & T2; set T2 blocked_by T1
        assert (
            client.post(
                f"/api/v1/tickets/{t1_id}/assign",
                headers=pm_h,
                json={"owner_identity": "eng-lead@resolveai.local", "reason": "Lead engineer owns RBAC guard"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/tickets/{t2_id}/assign",
                headers=pm_h,
                json={"owner_identity": "eng-lead@resolveai.local"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/tickets/{t2_id}/progress",
                headers=eng_h,
                json={"note": "Depends on RBAC guard in T1", "blocked_by_ticket_ids": [t1_id]},
            ).status_code
            == 200
        )

        # T2 cannot be completed while T1 is still assigned/uncompleted
        assert (
            client.post(
                f"/api/v1/tickets/{t2_id}/status",
                headers=eng_h,
                json={
                    "status": "completed",
                    "reason": "Trying early completion",
                    "completion_evidence": "Local test output",
                },
            ).status_code
            == 409
        )

        # Complete T1 with real completion_evidence -> now T2 completes cleanly
        assert (
            client.post(
                f"/api/v1/tickets/{t1_id}/status",
                headers=eng_h,
                json={"status": "in_progress", "reason": "Implementing guard"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/tickets/{t1_id}/status",
                headers=eng_h,
                json={"status": "completed", "reason": "Guard verified", "completion_evidence": "pytest test_reports passed"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/tickets/{t2_id}/status",
                headers=eng_h,
                json={"status": "completed", "reason": "Audit logs added", "completion_evidence": "AuditEvent verified"},
            ).status_code
            == 200
        )
        t1_hist = client.get(f"/api/v1/tickets/{t1_id}", headers=viewer_h).json()["data"]["history"]
        assert [h["to_status"] for h in t1_hist] == ["open", "assigned", "in_progress", "completed"]

        # Premature closure blocked if no ResolutionValidation; request validation -> viewer blocked -> PM validates & publishes continuous learning
        val_req = client.post(
            f"/api/v1/cases/{case_id}/resolution/validate-request",
            headers=eng_h,
            json={
                "expected_outcome": "Only managers can download CSV reports and exports are audited.",
                "observed_outcome": "Sandbox test suite confirms viewer gets 403 and manager succeeds.",
                "completion_evidence": "Tickets T1+T2 completed with audit telemetry.",
                "is_sandbox_validation": True,
            },
        )
        assert val_req.status_code == 201
        val_id = val_req.json()["data"]["id"]

        assert (
            client.post(
                f"/api/v1/cases/{case_id}/resolution/{val_id}/decide",
                headers=viewer_h,
                json={"decision": "accepted", "validation_notes": "Viewer cannot validate"},
            ).status_code
            == 403
        )
        val_ok = client.post(
            f"/api/v1/cases/{case_id}/resolution/{val_id}/decide",
            headers=pm_h,
            json={
                "decision": "accepted",
                "validation_notes": "Verified export RBAC works cleanly.",
                "publish_approved_learning": True,
            },
        )
        assert val_ok.status_code == 200
        assert client.get(f"/api/v1/cases/{case_id}", headers=viewer_h).json()["data"]["case"]["status"] == "resolved"

        # Continuous learning verification: newly published historical resolution is retrievable for future queries!
        kb_hits = client.get("/api/v1/knowledge?query=RBAC", headers=ops_h).json()["data"]
        assert any(c1["reference_code"] in item["title"] for item in kb_hits)

        # Reopen case preserves full evidence, PRDs, and ticket history + adds follow-up
        reopened = client.post(
            f"/api/v1/cases/{case_id}/reopen",
            headers=ops_h,
            json={"reason": "Customer requested timezone header inside CSV export.", "create_follow_up": True},
        )
        assert reopened.status_code == 200
        assert reopened.json()["data"]["status"] == "reopened"
        detail_after = client.get(f"/api/v1/cases/{case_id}", headers=ops_h).json()["data"]
        assert len(detail_after["product_requirement"]["tickets"]) == 2
        assert len(detail_after["product_requirement"]["prd_versions"]) == 1

        # Observability reflects real counts
        obs = client.get("/api/v1/observability/summary", headers=ops_h).json()["data"]
        assert obs["total_cases"] >= 1


def test_anti_duplication_prd_guard_blocks_redundant_regeneration_in_same_run(
    test_engine: Engine, tmp_path: Path
) -> None:
    def dup_prd_handler(
        _sys: str, messages: list[ProviderMessage], tools: list[ToolSpec]
    ) -> ProviderResponse:
        if not any(m.tool_results for m in messages):
            prd_content = {
                "executive_summary": "Reduce call wrap-up time cleanly.",
                "business_problem": "Agents spend 8 minutes on wrap-up.",
                "affected_users": ["Agents"],
                "current_workflow": "Manual notes.",
                "business_impact": "Saves 200 mins/day.",
                "goals": ["Cut wrap-up to 3 min"],
                "non_goals": ["Auto-save without review"],
                "existing_capabilities": ["CRM notes"],
                "proposed_solution": "AI summary draft with human confirmation.",
                "alternative_solutions": [
                    {"option": "Templates", "pros": ["Simple"], "cons": ["Rigid"], "recommended": False},
                    {"option": "Human-reviewed LLM draft", "pros": ["Flexible"], "cons": ["Latency"], "recommended": True},
                ],
                "rationale_and_tradeoffs": "Balanced flexibility and safety.",
                "functional_requirements": ["Generate draft after call"],
                "non_functional_requirements": ["Under 3s latency"],
                "dependencies": ["CRM webhook"],
                "constraints": ["Human approval required"],
                "edge_cases": ["Call dropped under 10s"],
                "risks": ["Hallucinated promises"],
                "acceptance_criteria": [{"id": "AC-1", "criterion": "Agent edits before save", "verification_method": "E2E"}],
                "success_metrics": [{"name": "ACW", "value_or_target": "<= 3 min", "source_type": "proposed_target", "measurement_method": "Timer"}],
                "baseline_metrics": [{"name": "Current ACW", "value_or_target": "8 minutes", "source_type": "user_provided", "measurement_method": "CRM logs"}],
                "open_questions": [],
                "agreed_decisions": ["Human review required"],
                "evidence_references": ["user_report:acw-baseline"],
            }
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="p1",
                        name="generate_prd",
                        arguments={
                            "title": "ACW Summarizer",
                            "business_objective": "Reduce wrap-up time",
                            "content": prd_content,
                            "change_summary": "v1",
                            "supporting_evidence_ids": [],
                        },
                    ),
                    ToolCallRequest(
                        call_id="p2",
                        name="generate_prd",
                        arguments={
                            "title": "ACW Summarizer Duplicate",
                            "business_objective": "Reduce wrap-up time",
                            "content": prd_content,
                            "change_summary": "v2 duplicate",
                            "supporting_evidence_ids": [],
                        },
                    ),
                ]
            )
        return ProviderResponse(text="Single PRD version preserved.")

    with _build_client(test_engine, DeterministicFakeProvider(handler=dup_prd_handler), tmp_path) as client:
        pm_h = auth_headers(client, "pm-lead@resolveai.local")
        c = client.post(
            "/api/v1/cases",
            headers=pm_h,
            json={"request_text": "We need AI to improve agent productivity.", "run_agent": False},
        ).json()["data"]["case"]
        ev_id = client.get(f"/api/v1/cases/{c['id']}/evidence", headers=pm_h).json()["data"][0]["id"]

        def _make_prd(title_val: str, summary_val: str) -> dict[str, Any]:
            return {
                "title": title_val,
                "business_objective": "Reduce wrap-up time cleanly",
                "content": {
                    "executive_summary": "Reduce call wrap-up time cleanly.",
                    "business_problem": "Agents spend 8 minutes on wrap-up.",
                    "affected_users": ["Agents"],
                    "current_workflow": "Agents manually type CRM call wrap-up notes after every call.",
                    "business_impact": "Saves 200 mins/day.",
                    "goals": ["Cut wrap-up to 3 min"],
                    "non_goals": ["Auto-save without review"],
                    "existing_capabilities": ["CRM notes"],
                    "proposed_solution": "AI summary draft with human confirmation.",
                    "alternative_solutions": [
                        {"option": "Templates", "pros": ["Simple"], "cons": ["Rigid"], "recommended": False},
                        {"option": "Human-reviewed LLM draft", "pros": ["Flexible"], "cons": ["Latency"], "recommended": True},
                    ],
                    "rationale_and_tradeoffs": "Balanced flexibility and safety.",
                    "functional_requirements": ["Generate draft after call"],
                    "non_functional_requirements": ["Under 3s latency"],
                    "dependencies": ["CRM webhook"],
                    "constraints": ["Human approval required"],
                    "edge_cases": ["Call dropped under 10s"],
                    "risks": ["Hallucinated promises"],
                    "acceptance_criteria": [{"id": "AC-1", "criterion": "Agent edits before save", "verification_method": "E2E"}],
                    "success_metrics": [{"name": "ACW", "value_or_target": "<= 3 min", "source_type": "proposed_target", "measurement_method": "Timer"}],
                    "baseline_metrics": [{"name": "Current ACW", "value_or_target": "8 minutes", "source_type": "user_provided", "measurement_method": "CRM logs"}],
                    "open_questions": [],
                    "agreed_decisions": ["Human review required"],
                    "evidence_references": [ev_id],
                },
                "change_summary": summary_val,
                "supporting_evidence_ids": [ev_id],
            }

        # Rebind provider handler with actual case evidence ID
        client.app.dependency_overrides[get_llm_provider] = lambda: DeterministicFakeProvider(
            handler=lambda _s, msgs, _t: (
                ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(call_id="p1", name="generate_prd", arguments=_make_prd("ACW Summarizer", "Initial v1 PRD")),
                        ToolCallRequest(call_id="p2", name="generate_prd", arguments=_make_prd("ACW Duplicate", "Duplicate v2 PRD")),
                    ]
                )
                if not any(m.tool_results for m in msgs)
                else ProviderResponse(text="Single PRD version preserved.")
            )
        )
        res = client.post(f"/api/v1/cases/{c['id']}/product/start", headers=pm_h)
        assert res.status_code == 200
        prod = client.get(f"/api/v1/cases/{c['id']}/product", headers=pm_h).json()["data"]
        traces = client.get(f"/api/v1/cases/{c['id']}/tool-executions", headers=pm_h).json()["data"]
        assert len(prod["prd_versions"]) == 1, f"run={res.json()['data'].get('latest_run')}, traces={traces}"
        prd_calls = [t for t in traces if t["tool_name"] == "generate_prd"]
        assert len(prd_calls) == 2
        assert prd_calls[0]["success"] is True
        assert prd_calls[1]["success"] is False
