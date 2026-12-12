"""Phase 1 integration tests for cases, memory, classification revision, guards, and recovery."""

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.agent.orchestrator import AgentOrchestrator, ConcurrentRunError
from app.agent.provider import (
    DeterministicFakeProvider,
    ProviderInvalidResponseError,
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
from app.core.identity import ROLE_PERMISSIONS, ActorContext
from app.main import create_app
from app.models import AgentRun, Base, Case, Message
from app.services.knowledge_seed import ensure_seed_data
from app.tools.registry import ToolRegistry
from tests.conftest import auth_headers


def _build_test_client(
    test_engine: Engine,
    provider: DeterministicFakeProvider,
    **settings_overrides: Any,
) -> TestClient:
    TestingSession = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)
    with TestingSession() as s:
        ensure_seed_data(s)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    cfg = Settings(
        environment="test",
        log_level="WARNING",
        **settings_overrides,
    )
    app = create_app(custom_settings=cfg)
    app.dependency_overrides[get_db_engine] = lambda: test_engine
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_llm_provider] = lambda: provider
    client = TestClient(app)
    client.headers.update(auth_headers(client))
    return client


def test_case_lifecycle_clarification_reclassification_and_restart_restoration(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "restart_persist.db"
    engine1 = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine1)
    Session1 = sessionmaker(bind=engine1, autocommit=False, autoflush=False)
    with Session1() as s:
        ensure_seed_data(s)

    # Scripted deterministic provider simulating Turn 1 (ask clarification, provisional bug)
    # and Turn 2 (search knowledge, record policy evidence, reclassify to configuration_operational)
    def turn_handler(
        _sys: str,
        messages: list[ProviderMessage],
        _tools: list[ToolSpec],
    ) -> ProviderResponse:
        last_msg = messages[-1]
        if last_msg.role == "user" and "after 7 PM" in (last_msg.text or ""):
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="c1",
                        name="update_classification",
                        arguments={
                            "classification": "bug",
                            "rationale": "Provisional hypothesis from user report of blocked calls.",
                            "is_provisional": True,
                            "confidence": 0.45,
                        },
                    ),
                    ToolCallRequest(
                        call_id="c2",
                        name="request_clarification",
                        arguments={
                            "questions": [
                                "Which customer timezone and dialer queue are seeing the 7 PM block?"
                            ],
                            "reason": "Need scope before checking configuration or policy.",
                        },
                    ),
                ],
                prompt_tokens=100,
                completion_tokens=40,
                total_tokens=140,
                latency_ms=15.0,
            )
        if last_msg.role == "tool" and any(r.name == "request_clarification" for r in last_msg.tool_results):
            return ProviderResponse(
                text="I've provisionally logged this and need one detail: which customer timezone and dialer queue are affected?",
                prompt_tokens=120,
                completion_tokens=25,
                total_tokens=145,
                latency_ms=12.0,
            )
        if last_msg.role == "user" and "IST queue" in (last_msg.text or ""):
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="c3",
                        name="update_case_context",
                        arguments={
                            "add_established_facts": ["Affects IST outbound dialer queue after 19:00 local time."],
                            "context_summary": "Outbound calling blocked after 7 PM in IST dialer queue.",
                        },
                    ),
                    ToolCallRequest(
                        call_id="c4",
                        name="search_knowledge",
                        arguments={"query": "outbound calling 7 PM policy"},
                    ),
                ],
                prompt_tokens=130,
                completion_tokens=35,
                total_tokens=165,
                latency_ms=14.0,
            )
        if last_msg.role == "tool" and any(r.name == "search_knowledge" for r in last_msg.tool_results):
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="c5",
                        name="record_evidence",
                        arguments={
                            "evidence_type": "knowledge_policy",
                            "source": "sample_sandbox_policy:outbound_calling_v1",
                            "content": "Outbound calling hours strictly 08:00-19:00 local time.",
                            "provenance": "knowledge_base_active_policy",
                            "verification_status": "policy_verified",
                        },
                    ),
                ],
                prompt_tokens=150,
                completion_tokens=30,
                total_tokens=180,
                latency_ms=11.0,
            )
        if last_msg.role == "tool" and any(r.name == "record_evidence" for r in last_msg.tool_results):
            ev_id = last_msg.tool_results[0].output["evidence_id"]
            return ProviderResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id="c6",
                        name="update_classification",
                        arguments={
                            "classification": "configuration_operational",
                            "subtype": "intentional_compliance_policy",
                            "rationale": "Policy outbound-calling-hours-policy mandates blocking calls after 7 PM.",
                            "supporting_evidence_ids": [ev_id],
                            "is_provisional": False,
                            "confidence": 0.96,
                        },
                    ),
                    ToolCallRequest(
                        call_id="c7",
                        name="mark_context_sufficient",
                        arguments={
                            "explanation": "Verified intentional 7 PM outbound calling compliance policy; requires governance review if change desired.",
                            "confirmed_classification": "configuration_operational",
                            "subtype": "intentional_compliance_policy",
                        },
                    ),
                ],
                prompt_tokens=160,
                completion_tokens=45,
                total_tokens=205,
                latency_ms=13.0,
            )
        return ProviderResponse(
            text="Based on the Outbound Customer Calling Hours Policy, the 7 PM block is intentional operational compliance rather than a bug. I've routed this for human governance review.",
            prompt_tokens=170,
            completion_tokens=32,
            total_tokens=202,
            latency_ms=10.0,
        )

    provider1 = DeterministicFakeProvider(handler=turn_handler)
    with _build_test_client(engine1, provider1) as client1:
        create_res = client1.post(
            "/api/v1/cases",
            json={
                "request_text": "The system is not allowing agents to call customers after 7 PM. Please fix this."
            },
        )
        assert create_res.status_code == 201
        created = create_res.json()["data"]
        case_id = created["case"]["id"]
        assert created["case"]["current_classification"] == "bug"
        assert created["case"]["classification_provisional"] is True
        assert created["case"]["status"] == "awaiting_user"
        assert len(created["conversation"]["messages"]) == 2
        assert [m["sequence_number"] for m in created["conversation"]["messages"]] == [1, 2]

    engine1.dispose()

    # Simulate full backend restart with brand-new SQLAlchemy engine & FastAPI app
    engine2 = create_db_engine(f"sqlite:///{db_file}")
    provider2 = DeterministicFakeProvider(handler=turn_handler)
    with _build_test_client(engine2, provider2) as client2:
        # Verify persisted case and conversation restored cleanly
        detail_res = client2.get(f"/api/v1/cases/{case_id}")
        assert detail_res.status_code == 200
        detail = detail_res.json()["data"]
        assert detail["active_conversation"]["messages"][0]["sequence_number"] == 1
        assert detail["active_conversation"]["messages"][1]["sequence_number"] == 2

        # Continue conversation after restart
        msg_res = client2.post(
            f"/api/v1/cases/{case_id}/messages",
            json={"content": "It happens in the IST queue."},
        )
        assert msg_res.status_code == 200
        updated = msg_res.json()["data"]
        assert updated["case"]["current_classification"] == "configuration_operational"
        assert updated["case"]["classification_subtype"] == "intentional_compliance_policy"
        assert updated["case"]["classification_provisional"] is False
        assert updated["case"]["status"] == "awaiting_human_review"
        assert "Affects IST outbound dialer queue after 19:00 local time." in updated["case"]["established_facts"]
        assert [m["sequence_number"] for m in updated["conversation"]["messages"]] == [1, 2, 3, 4]

        # Verify classification history preserved both entries (never overwritten)
        cls_res = client2.get(f"/api/v1/cases/{case_id}/classifications")
        history = cls_res.json()["data"]
        assert len(history) == 2
        assert history[0]["new_classification"] == "bug"
        assert history[1]["previous_classification"] == "bug"
        assert history[1]["new_classification"] == "configuration_operational"

        # Verify evidence distinguishes user claims vs policy_verified
        ev_res = client2.get(f"/api/v1/cases/{case_id}/evidence")
        ev_items = ev_res.json()["data"]
        statuses = {e["verification_status"] for e in ev_items}
        assert "unverified_user_claim" in statuses
        assert "policy_verified" in statuses

        # Verify provider received established facts snapshot on turn 2 (avoiding redundant questions)
        second_turn_first_msg = provider2.calls[0]["messages"][0].text or ""
        assert "Established Facts" in second_turn_first_msg
        assert "IST" in second_turn_first_msg

    engine2.dispose()


def test_agent_enforces_iteration_limit_and_prevents_repeated_identical_calls(
    test_engine: Engine,
) -> None:
    # Always returns the exact same tool call forever -> must be stopped by duplicate/iteration guards
    infinite_loop_provider = DeterministicFakeProvider(
        handler=lambda _s, _m, _t: ProviderResponse(
            tool_calls=[
                ToolCallRequest(
                    call_id="loop-1",
                    name="get_case_context",
                    arguments={"include_messages": True, "max_messages": 12},
                )
            ],
            prompt_tokens=10,
            completion_tokens=10,
            total_tokens=20,
        )
    )
    with _build_test_client(
        test_engine,
        infinite_loop_provider,
        agent_max_iterations=4,
        agent_max_tool_calls=6,
    ) as client:
        res = client.post(
            "/api/v1/cases",
            json={"request_text": "The collection dashboard numbers look wrong."},
        )
        assert res.status_code == 201
        data = res.json()["data"]
        run = data["latest_run"]
        assert run["status"] == "max_iterations_reached"
        assert run["stop_reason"] == "repeated_identical_tool_calls"
        # Only executed the identical tool once; blocked repeats
        assert run["tool_calls_count"] == 1


def test_failed_provider_run_preserves_messages_and_supports_recovery(
    test_engine: Engine,
) -> None:
    flaky_provider = DeterministicFakeProvider(
        responses=[
            ProviderTimeoutError("Gemini request timed out after 30.0s"),
            ProviderResponse(
                text="Recovered! Which specific metric on the collection dashboard looks wrong?",
                prompt_tokens=50,
                completion_tokens=20,
                total_tokens=70,
                latency_ms=11.0,
            ),
        ]
    )
    with _build_test_client(test_engine, flaky_provider) as client:
        # 1. Create case while provider fails -> case & user message must be saved cleanly
        create_res = client.post(
            "/api/v1/cases",
            json={"request_text": "Collection dashboard totals seem inaccurate."},
        )
        assert create_res.status_code == 201
        created = create_res.json()["data"]
        case_id = created["case"]["id"]
        assert created["provider_error"]["code"] == "PROVIDER_TIMEOUT"
        assert created["latest_run"]["status"] == "timed_out"
        assert created["case"]["active_run_id"] is None
        assert len(created["conversation"]["messages"]) == 1

        # 2. Retry via POST /runs -> succeeds cleanly and appends assistant response
        retry_res = client.post(f"/api/v1/cases/{case_id}/runs")
        assert retry_res.status_code == 200
        recovered = retry_res.json()["data"]
        assert recovered["latest_run"]["status"] == "completed"
        assert len(recovered["conversation"]["messages"]) == 2
        assert "Which specific metric" in recovered["assistant_message"]["content"]


def test_direct_run_endpoint_returns_http_error_on_invalid_provider_output(
    test_engine: Engine,
) -> None:
    bad_provider = DeterministicFakeProvider(
        responses=[ProviderInvalidResponseError("Malformed candidate payload")]
    )
    with _build_test_client(test_engine, bad_provider) as client:
        create_res = client.post(
            "/api/v1/cases",
            json={
                "request_text": "We need AI to improve agent productivity.",
                "run_agent": False,
            },
        )
        case_id = create_res.json()["data"]["case"]["id"]

        run_res = client.post(f"/api/v1/cases/{case_id}/runs")
        assert run_res.status_code == 502
        body = run_res.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "PROVIDER_INVALID_RESPONSE"


def test_concurrent_agent_run_protection(db_session: Session) -> None:
    actor = ActorContext(
        identity="pm@resolveai.local",
        display_name="PM",
        role="product_manager",
        permissions=ROLE_PERMISSIONS["product_manager"],
    )
    from app.services.case_service import create_case_with_initial_message

    case, conv, _ = create_case_with_initial_message(
        db_session,
        request_text="Concurrent run lock test case.",
        title=None,
        actor=actor,
    )
    case.active_run_id = "existing-running-job"
    db_session.commit()

    orchestrator = AgentOrchestrator(
        provider=DeterministicFakeProvider(),
        tool_registry=ToolRegistry(),
        settings=Settings(environment="test"),
    )
    import pytest

    with pytest.raises(ConcurrentRunError) as exc_info:
        orchestrator.run_turn(
            db=db_session,
            case=case,
            conversation_id=conv.id,
            actor=actor,
        )
    assert exc_info.value.status_code == 409
