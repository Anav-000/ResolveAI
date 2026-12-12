"""Phase 3 tests for PRD schemas, versioning, conflicts, approvals, tickets, RBAC, and recovery."""

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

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
from app.models import Base, Case, PRDVersion, ProductRequirement, RequirementDecision
from app.models.enums import CaseClassification, CaseStatus
from app.schemas.product import StructuredPRDSchema
from app.services.knowledge_seed import ensure_seed_data
from tests.conftest import auth_headers


def _valid_prd_payload(
    *,
    proposed_solution: str = "AI-assisted call summarization with human review before saving to CRM.",
    agreed_decisions: list[str] | None = None,
    evidence_ids: list[str] | None = None,
    unresolved_gaps: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "executive_summary": "Reduce call wrap-up duration from 8 minutes to 3 minutes via review-gated CRM summaries.",
        "business_problem": "Agents spend 8 minutes per call writing manual CRM notes across 40 calls/day.",
        "affected_users": ["Collection Agents", "Collection Supervisors"],
        "current_workflow": "Agents finish calls and manually type wrap-up notes into CRM.",
        "business_impact": "Saves up to 200 agent-minutes/day per agent while preserving note accuracy.",
        "goals": ["Cut after-call work (ACW) to <= 3 minutes", "Require human confirmation before save"],
        "non_goals": ["Fully autonomous unreviewed note posting"],
        "existing_capabilities": ["Existing CRM call wrap-up storage", "Outbound calling hours policy"],
        "proposed_solution": proposed_solution,
        "alternative_solutions": [
            {
                "option": "Structured CRM quick-disposition templates only",
                "pros": ["Low latency", "Zero LLM cost"],
                "cons": ["Does not capture free-form Promise-to-Pay context"],
                "recommended": False,
            },
            {
                "option": "Hybrid template + review-gated LLM draft summary",
                "pros": ["Preserves human verification", "Reduces ACW cleanly"],
                "cons": ["Requires redaction/authorisation boundary"],
                "recommended": True,
            },
        ],
        "rationale_and_tradeoffs": "Human-reviewed drafts deliver speed without hallucination risk.",
        "functional_requirements": [
            "Generate draft wrap-up summary after call completion",
            "Require explicit agent approval click before persisting to CRM",
        ],
        "non_functional_requirements": [
            "Block external unauthorised PII egress",
            "Draft ready within 5s of call end",
        ],
        "dependencies": ["Existing CRM call notes API"],
        "constraints": ["Customer data must not leave authorized boundary"],
        "edge_cases": ["Call disconnects before disposition", "Agent rejects AI draft and types manual note"],
        "risks": ["Draft inaccuracies if audio transcript missing"],
        "acceptance_criteria": [
            {
                "id": "AC-1",
                "criterion": "AI wrap-up draft stays editable and is never saved without agent confirmation.",
                "verification_method": "Integration UI & API gate test",
            }
        ],
        "success_metrics": [
            {
                "name": "Target after-call note time",
                "value_or_target": "<= 3 minutes",
                "source_type": "user_provided",
                "measurement_method": "CRM wrap-up timestamp delta",
            }
        ],
        "baseline_metrics": [
            {
                "name": "Baseline after-call note time",
                "value_or_target": "8 minutes across ~40 calls/day",
                "source_type": "user_provided",
                "measurement_method": "Supervisor workflow observation",
            }
        ],
        "open_questions": [],
        "agreed_decisions": agreed_decisions or ["Human review is mandatory before saving notes."],
        "evidence_references": evidence_ids or ["ev-placeholder"],
        "unresolved_material_gaps": unresolved_gaps or [],
    }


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
    client = TestClient(app)
    client.headers.update(auth_headers(client))
    return client


def test_prd_schema_rejects_fabricated_proposed_target_in_baseline() -> None:
    payload = _valid_prd_payload()
    payload["baseline_metrics"] = [
        {
            "name": "Baseline AHT",
            "value_or_target": "3 minutes",
            "source_type": "proposed_target",
            "measurement_method": "Guess",
        }
    ]
    with pytest.raises(ValidationError):
        StructuredPRDSchema.model_validate(payload)


def test_immutable_prd_versioning_evidence_persistence_and_restart(tmp_path: Path) -> None:
    db_file = tmp_path / "phase3_restart.db"
    engine1 = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine1)

    def handler1(_sys: str, messages: list[ProviderMessage], _tools: list[ToolSpec]) -> ProviderResponse:
        last = messages[-1]
        if last.role == "user":
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(call_id="p1", name="retrieve_existing_capabilities", arguments={"area": "crm agent productivity"}),
                    ToolCallRequest(
                        call_id="p2",
                        name="record_requirement_decision",
                        arguments={
                            "statement": "Human review is required before saving AI call notes.",
                            "category": "workflow",
                        },
                    ),
                ]
            )
        if last.role == "tool":
            names = {tr.name for tr in last.tool_results}
            if "record_requirement_decision" in names:
                return ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="p3",
                            name="retrieve_product_context",
                            arguments={},
                        )
                    ]
                )
            if "retrieve_product_context" in names:
                # Grab the case's initial user evidence ID cleanly from snapshot text or record a new evidence
                return ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="p4",
                            name="record_evidence",
                            arguments={
                                "evidence_type": "agent_inference",
                                "source": "capability_synthesis",
                                "content": "Existing CRM supports notes; human gate required.",
                                "provenance": "pm_discovery",
                                "verification_status": "tool_verified",
                            },
                        )
                    ]
                )
            if "record_evidence" in names:
                ev_id = last.tool_results[0].output["evidence_id"]
                return ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="p5",
                            name="generate_prd",
                            arguments={
                                "title": "Agent Call Wrap-Up Assistant",
                                "business_objective": "Reduce after-call wrap-up duration from 8m to 3m.",
                                "content": _valid_prd_payload(evidence_ids=[ev_id]),
                                "change_summary": "Initial PRD draft v1",
                                "supporting_evidence_ids": [ev_id],
                            },
                        )
                    ]
                )
            if "generate_prd" in names:
                return ProviderResponse(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="p6",
                            name="request_prd_approval",
                            arguments={
                                "required_role": "product_manager",
                                "summary": "PRD v1 ready for stakeholder review.",
                            },
                        )
                    ]
                )
        return ProviderResponse(text="PRD v1 generated and submitted for stakeholder approval.")

    provider1 = DeterministicFakeProvider(handler=handler1)
    with _build_client(engine1, provider1, tmp_path) as client1:
        c = client1.post(
            "/api/v1/cases",
            json={"request_text": "We need AI to improve agent productivity.", "run_agent": False},
        ).json()["data"]["case"]
        case_id = c["id"]

        res = client1.post(f"/api/v1/cases/{case_id}/product/start")
        assert res.status_code == 200
        assert res.json()["data"]["case"]["status"] == "awaiting_stakeholder_approval"

        prod = client1.get(f"/api/v1/cases/{case_id}/product").json()["data"]
        assert prod["current_version_number"] == 1
        assert prod["prd_versions"][0]["approval_status"] == "awaiting_approval"
        assert len(prod["decisions"]) == 1
        ev_id = prod["prd_versions"][0]["supporting_evidence_ids"][0]
        v1_id = prod["prd_versions"][0]["id"]

        # Invalid evidence ID must be rejected
        with sessionmaker(bind=engine1)() as s:
            from app.tools.product_tools import GeneratePRDInput, handle_generate_prd
            from app.tools.registry import ToolRuntimeContext
            from app.core.identity import ActorContext, ROLE_PERMISSIONS
            from app.core.exceptions import AppError

            case_obj = s.query(Case).filter(Case.id == case_id).one()
            ctx = ToolRuntimeContext(
                db=s,
                case=case_obj,
                conversation_id="c",
                agent_run_id="r",
                actor=ActorContext("pm-lead@resolveai.local", "PM", "product_manager", ROLE_PERMISSIONS["product_manager"]),
                settings=Settings(),
            )
            with pytest.raises(AppError) as bad_ev:
                handle_generate_prd(
                    ctx,
                    GeneratePRDInput(
                        title="X Title",
                        business_objective="Valid objective here",
                        content=StructuredPRDSchema.model_validate(_valid_prd_payload(evidence_ids=["missing-ev"])),
                        change_summary="Should fail",
                        supporting_evidence_ids=["missing-ev"],
                    ),
                )
            assert bad_ev.value.code == "INVALID_EVIDENCE_REFERENCE"

    engine1.dispose()

    # Restart simulation: open fresh engine against same DB and revise PRD v1 -> v2
    engine2 = create_db_engine(f"sqlite:///{db_file}")
    def handler2(_sys: str, messages: list[ProviderMessage], _tools: list[ToolSpec]) -> ProviderResponse:
        last = messages[-1]
        if last.role == "user":
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="r1",
                        name="revise_prd",
                        arguments={
                            "content": _valid_prd_payload(
                                proposed_solution="Non-conflicting refinement: include CRM quick-disposition shortcut alongside human-reviewed AI notes.",
                                evidence_ids=[ev_id],
                            ),
                            "change_summary": "Added CRM quick-disposition shortcut (v2)",
                            "supporting_evidence_ids": [ev_id],
                            "material_change": False,
                        },
                    )
                ]
            )
        return ProviderResponse(text="PRD v2 created while preserving v1 immutably.")

    with _build_client(engine2, DeterministicFakeProvider(handler=handler2), tmp_path) as client2:
        r2 = client2.post(f"/api/v1/cases/{case_id}/messages", json={"content": "Also support CRM quick-disposition shortcut."})
        assert r2.status_code == 200
        prod2 = client2.get(f"/api/v1/cases/{case_id}/product").json()["data"]
        assert prod2["current_version_number"] == 2
        assert len(prod2["prd_versions"]) == 2
        v2, v1 = prod2["prd_versions"][0], prod2["prd_versions"][1]
        assert v1["id"] == v1_id
        assert v2["previous_version_id"] == v1_id
        assert "CRM quick-disposition" in v2["content"]["proposed_solution"]
        assert "CRM quick-disposition" not in v1["content"]["proposed_solution"]
    engine2.dispose()


def test_stakeholder_conflict_blocking_rbac_and_approval_lifecycle(
    test_engine: Engine, tmp_path: Path
) -> None:
    def handler(_sys: str, messages: list[ProviderMessage], _tools: list[ToolSpec]) -> ProviderResponse:
        last = messages[-1]
        text = (last.text or "") if last.role == "user" else ""
        if last.role == "user" and "Only managers" in text:
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="c1",
                        name="detect_requirement_conflict",
                        arguments={
                            "candidate_statement": "Only managers should be allowed to download customer collection reports.",
                            "stakeholder_identity": "compliance-manager@resolveai.local",
                        },
                    )
                ]
            )
        if last.role == "tool" and last.tool_results[0].name == "detect_requirement_conflict":
            decs = last.tool_results[0].output["agreed_decisions"]
            dec_id = decs[0]["id"]
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="c2",
                        name="record_requirement_conflict",
                        arguments={
                            "existing_decision_id": dec_id,
                            "existing_statement": decs[0]["statement"],
                            "conflicting_statement": "Only managers should be allowed to download customer collection reports.",
                            "stakeholder_a_identity": "ops-manager@resolveai.local",
                            "stakeholder_b_identity": "compliance-manager@resolveai.local",
                            "explanation": "Direct contradiction between agent-wide export and manager-only download access.",
                            "business_implications": "Risk of PII leakage vs operational reporting overhead.",
                            "technical_implications": "Must enforce role checks and PII masking at export API.",
                            "resolution_options": [
                                "Restrict CSV download to Operations/Compliance Managers only",
                                "Allow masked agent aggregate downloads with full audit logging",
                            ],
                            "severity": "material",
                        },
                    )
                ]
            )
        if last.role == "tool" and last.tool_results[0].name == "record_requirement_conflict":
            return ProviderResponse(text="Material conflict recorded between Operations Manager and Compliance Manager.")

        if last.role == "user" and "All agents" in text:
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="a1",
                        name="record_requirement_decision",
                        arguments={
                            "statement": "All agents should be able to download customer collection reports.",
                            "category": "access_control",
                            "stakeholder_identity": "ops-manager@resolveai.local",
                            "title": "Customer Collection Report Export",
                            "business_objective": "Enable report export.",
                        },
                    ),
                    ToolCallRequest(
                        call_id="a2",
                        name="record_evidence",
                        arguments={
                            "evidence_type": "human_review",
                            "source": "stakeholder:ops-manager",
                            "content": "Ops Manager requested report download for all agents.",
                            "provenance": "ops-manager@resolveai.local",
                            "verification_status": "human_verified",
                        },
                    ),
                ]
            )
        if last.role == "tool" and any(tr.name == "record_evidence" for tr in last.tool_results):
            ev_id = next(tr.output["evidence_id"] for tr in last.tool_results if tr.name == "record_evidence")
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="a3",
                        name="generate_prd",
                        arguments={
                            "title": "Customer Collection Report Export",
                            "business_objective": "Enable report export for collection staff.",
                            "content": _valid_prd_payload(
                                proposed_solution="Enable report exports across all agents.",
                                agreed_decisions=["All agents should be able to download customer collection reports."],
                                evidence_ids=[ev_id],
                            ),
                            "change_summary": "Initial v1 reflecting Ops request",
                            "supporting_evidence_ids": [ev_id],
                        },
                    )
                ]
            )
        if last.role == "tool" and last.tool_results[0].name == "generate_prd":
            return ProviderResponse(text="Initial PRD v1 drafted from Operations Manager requirement.")

        # Post-resolution PRD v2 + approval request + tickets
        if last.role == "user" and "Approved resolution" in text:
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="v2a",
                        name="record_evidence",
                        arguments={
                            "evidence_type": "human_review",
                            "source": "conflict_resolution",
                            "content": "Resolved in favor of manager-only download.",
                            "provenance": "pm-lead@resolveai.local",
                            "verification_status": "human_verified",
                        },
                    )
                ]
            )
        return ProviderResponse(text="Updated PRD state processed.")

    provider = DeterministicFakeProvider(handler=handler)
    with _build_client(test_engine, provider, tmp_path) as client:
        ops_headers = auth_headers(client, "ops-manager@resolveai.local")
        compliance_headers = auth_headers(client, "compliance-manager@resolveai.local")
        viewer_headers = auth_headers(client, "viewer@resolveai.local")
        eng_headers = auth_headers(client, "eng-lead@resolveai.local")
        pm_headers = auth_headers(client, "pm-lead@resolveai.local")

        # 1. Stakeholder A (ops-manager) creates requirement
        c1 = client.post(
            "/api/v1/cases",
            headers=ops_headers,
            json={
                "request_text": "All agents should be able to download customer collection reports.",
                "run_agent": False,
            },
        ).json()["data"]["case"]
        case_id = c1["id"]

        start1 = client.post(
            f"/api/v1/cases/{case_id}/product/start",
            headers=ops_headers,
        )
        assert start1.status_code == 200

        prod1 = client.get(f"/api/v1/cases/{case_id}/product").json()["data"]
        v1_id = prod1["prd_versions"][0]["id"]
        assert prod1["decisions"][0]["stakeholder_identity"] == "ops-manager@resolveai.local"

        # 2. Stakeholder B (compliance-manager) introduces conflicting constraint
        msg_b = client.post(
            f"/api/v1/cases/{case_id}/messages",
            headers=compliance_headers,
            json={"content": "Only managers should be allowed to download customer collection reports."},
        )
        assert msg_b.status_code == 200
        assert msg_b.json()["data"]["case"]["status"] == "requirement_conflict"

        prod_conf = client.get(f"/api/v1/cases/{case_id}/product").json()["data"]
        assert len(prod_conf["conflicts"]) == 1
        conflict = prod_conf["conflicts"][0]
        assert conflict["stakeholder_a_identity"] == "ops-manager@resolveai.local"
        assert conflict["stakeholder_b_identity"] == "compliance-manager@resolveai.local"
        assert prod_conf["decisions"][0]["status"] == "agreed"  # Never overwritten!

        # 3. Approval & ticket generation BLOCKED while unresolved conflict exists
        blocked_appr = client.post(
            f"/api/v1/cases/{case_id}/prd/versions/{v1_id}/decision",
            json={"decision": "approved", "comments": "Trying to bypass conflict"},
        )
        assert blocked_appr.status_code == 409
        assert blocked_appr.json()["error"]["code"] == "UNRESOLVED_REQUIREMENT_CONFLICT"

        blocked_tkt = client.post(
            f"/api/v1/cases/{case_id}/prd/versions/{v1_id}/tickets/generate",
            json={"tickets": [{"title": "Illegal ticket", "description": "Unapproved PRD ticket should fail.", "scope": "reports.py", "acceptance_criteria": ["Blocked"]}]},
        )
        assert blocked_tkt.status_code == 403

        # 4. RBAC enforcement: viewer & engineer cannot resolve conflicts or approve PRDs
        viewer_res = client.post(
            f"/api/v1/cases/{case_id}/conflicts/{conflict['id']}/resolve",
            headers=viewer_headers,
            json={"approved_resolution": "Manager-only download"},
        )
        assert viewer_res.status_code == 403

        eng_appr = client.post(
            f"/api/v1/cases/{case_id}/prd/versions/{v1_id}/decision",
            headers=eng_headers,
            json={"decision": "approved", "comments": "Engineer cannot approve PRD"},
        )
        assert eng_appr.status_code == 403

        # Spoofed X-ResolveAI-Actor header explicitly rejected
        bad_actor = client.post(
            f"/api/v1/cases/{case_id}/prd/versions/{v1_id}/decision",
            headers={"X-ResolveAI-Actor": "rogue@evil.local"},
            json={"decision": "approved", "comments": "Fake actor"},
        )
        assert bad_actor.status_code == 403

        # 5. Authorised PM resolves conflict -> supersedes decision cleanly
        res_ok = client.post(
            f"/api/v1/cases/{case_id}/conflicts/{conflict['id']}/resolve",
            headers=pm_headers,
            json={"approved_resolution": "Only managers may download customer collection reports."},
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["data"]["resolution_status"] == "resolved"

        # 6. PM approves PRD v1 -> revises to v2 (invalidating v1 approval) -> stale v1 blocked -> approve v2 -> idempotent tickets
        appr_v1 = client.post(
            f"/api/v1/cases/{case_id}/prd/versions/{v1_id}/decision",
            json={"decision": "approved", "comments": "Approving v1 cleanly"},
        )
        assert appr_v1.status_code == 200
        assert appr_v1.json()["data"]["status"] == "approved"

        # Simulate material revision v1 -> v2 directly via service to check invalidation & stale rejection
        TestingSession = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)
        with TestingSession() as s:
            from app.services.product_service import create_immutable_prd_version

            c_obj = s.query(Case).filter(Case.id == case_id).one()
            r_obj = s.query(ProductRequirement).filter(ProductRequirement.case_id == case_id).one()
            ev_id = prod_conf["prd_versions"][0]["supporting_evidence_ids"][0]
            v2_obj = create_immutable_prd_version(
                s,
                case=c_obj,
                req=r_obj,
                content=StructuredPRDSchema.model_validate(
                    _valid_prd_payload(
                        proposed_solution="Manager-only report CSV export with audit logging.",
                        agreed_decisions=["Only managers may download customer collection reports."],
                        evidence_ids=[ev_id],
                    )
                ),
                change_summary="Updated to reflect conflict resolution (v2)",
                author_identity="agent:pm-lead@resolveai.local",
                supporting_evidence_ids=[ev_id],
                material_change=True,
            )
            s.commit()
            v2_id = v2_obj.id

        # v1 approval is now invalidated; stale v1 decision rejected
        stale_v1 = client.post(
            f"/api/v1/cases/{case_id}/prd/versions/{v1_id}/decision",
            json={"decision": "approved", "comments": "Stale version"},
        )
        assert stale_v1.status_code == 409
        assert stale_v1.json()["error"]["code"] == "STALE_PRD_VERSION"

        prod_after_rev = client.get(f"/api/v1/cases/{case_id}/product").json()["data"]
        assert any(a["status"] == "invalidated" for a in prod_after_rev["approvals"])

        # Stale optimistic requirement version rejected
        stale_req = client.post(
            f"/api/v1/cases/{case_id}/prd/versions/{v2_id}/decision",
            json={"decision": "approved", "comments": "Good", "expected_requirement_version": 1},
        )
        assert stale_req.status_code == 409
        assert stale_req.json()["error"]["code"] == "STALE_REQUIREMENT_VERSION"

        # Approve v2 cleanly
        appr_v2 = client.post(
            f"/api/v1/cases/{case_id}/prd/versions/{v2_id}/decision",
            json={"decision": "approved", "comments": "Approved v2 for ticket breakdown."},
        )
        assert appr_v2.status_code == 200

        # Generate tickets twice -> idempotent deduplication!
        ticket_payload = {
            "tickets": [
                {
                    "title": "Add manager-only CSV collection export endpoint",
                    "description": "Implement GET /reports/collection/export with strict manager RBAC and PII masking.",
                    "scope": "sandbox/collection_app/services/reports.py",
                    "acceptance_criteria": ["Managers receive CSV", "Agents receive 403 Forbidden"],
                    "dependencies": ["Existing report totals query"],
                    "edge_cases": ["Empty date returns CSV headers only"],
                    "priority": "high",
                }
            ]
        }
        t1 = client.post(f"/api/v1/cases/{case_id}/prd/versions/{v2_id}/tickets/generate", json=ticket_payload)
        assert t1.status_code == 200
        assert len(t1.json()["data"]) == 1
        assert t1.json()["data"][0]["assigned_role"] == "unassigned_engineering_queue"

        t2 = client.post(f"/api/v1/cases/{case_id}/prd/versions/{v2_id}/tickets/generate", json=ticket_payload)
        assert t2.status_code == 200
        assert len(t2.json()["data"]) == 1  # No duplicates!

        # Verify PRDs / Approvals / Tickets list endpoints
        assert len(client.get("/api/v1/prds").json()["data"]) == 1
        assert len(client.get("/api/v1/tickets").json()["data"]) == 1
        assert len(client.get("/api/v1/approvals").json()["data"]["approvals"]) >= 2


def test_provider_failure_during_prd_generation_preserves_state_and_resumes(
    test_engine: Engine, tmp_path: Path
) -> None:
    provider = DeterministicFakeProvider(
        responses=[
            ProviderTimeoutError("Gemini timeout during PRD discovery"),
            ProviderResponse(text="Resumed product discovery cleanly after timeout."),
        ]
    )
    with _build_client(test_engine, provider, tmp_path) as client:
        c = client.post(
            "/api/v1/cases",
            json={"request_text": "Need AI assistant for agent notes.", "run_agent": False},
        ).json()["data"]["case"]
        case_id = c["id"]

        fail_res = client.post(f"/api/v1/cases/{case_id}/product/start")
        assert fail_res.status_code == 504

        prod = client.get(f"/api/v1/cases/{case_id}/product").json()["data"]
        assert prod is not None
        assert prod["status"] == "discovering"

        resume_res = client.post(f"/api/v1/cases/{case_id}/runs")
        assert resume_res.status_code == 200
        assert "Resumed product discovery" in resume_res.json()["data"]["assistant_message"]["content"]
