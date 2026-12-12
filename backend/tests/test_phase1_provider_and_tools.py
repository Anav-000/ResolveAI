"""Phase 1 tests for provider abstraction, tool registry, validation, and security bounds."""

from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.agent.provider import (
    DeterministicFakeProvider,
    GeminiProvider,
    ProviderInvalidResponseError,
    ProviderRateLimitError,
    ProviderResponse,
    ProviderTimeoutError,
)
from app.api.v1.cases import get_llm_provider
from app.api.v1.health import get_db_engine
from app.core.config import Settings
from app.core.identity import ROLE_PERMISSIONS, ActorContext
from app.main import create_app
from app.models import ToolExecutionRecord
from app.models.enums import CaseStatus
from app.services.case_service import create_case_with_initial_message
from app.services.knowledge_seed import ensure_seed_data
from app.services.workflow import InvalidStateTransitionError, validate_transition
from app.tools.registry import ToolRegistry, ToolRuntimeContext


def test_provider_status_endpoint_never_exposes_api_key(test_engine: Engine) -> None:
    secret_key = "AIzaSySecretUnitTestKeyShouldNeverLeak123"
    test_settings = Settings(
        environment="test",
        log_level="WARNING",
        gemini_api_key=secret_key,
        gemini_model="gemini-2.5-flash",
    )
    app = create_app(custom_settings=test_settings)
    app.dependency_overrides[get_db_engine] = lambda: test_engine

    with TestClient(app) as client:
        res = client.get("/api/v1/provider/status")

    assert res.status_code == 200
    raw_text = res.text
    assert secret_key not in raw_text
    body = res.json()
    assert body["data"]["provider"] == "gemini"
    assert body["data"]["model"] == "gemini-2.5-flash"
    assert body["data"]["configured"] is True


def test_gemini_provider_handles_rate_limit_retries_and_timeout() -> None:
    settings = Settings(
        environment="test",
        gemini_api_key="AIzaSyFakeButNonPlaceholderKeyForUnitTest99",
        gemini_model="gemini-2.5-flash",
        llm_max_retries=2,
        llm_retry_backoff_seconds=0.1,
    )
    provider = GeminiProvider(settings)

    class _FakeRateLimitExc(Exception):
        status_code = 429

    class _FakeModels:
        def __init__(self) -> None:
            self.calls = 0

        def generate_content(self, **_kwargs):
            self.calls += 1
            raise _FakeRateLimitExc("RESOURCE_EXHAUSTED rate limit")

    class _FakeClient:
        def __init__(self) -> None:
            self.models = _FakeModels()

    fake_client = _FakeClient()
    with patch.object(provider, "_build_client", return_value=fake_client):
        with pytest.raises(ProviderRateLimitError):
            provider.generate_turn(system_instruction="sys", messages=[], tools=[])
    assert fake_client.models.calls == 3  # 1 initial + 2 retries

    # Timeout test
    class _TimeoutModels:
        def generate_content(self, **_kwargs):
            raise TimeoutError("timed out")

    fake_client.models = _TimeoutModels()
    with patch.object(provider, "_build_client", return_value=fake_client):
        with pytest.raises(ProviderTimeoutError):
            provider.generate_turn(system_instruction="sys", messages=[], tools=[])


def test_gemini_provider_rejects_invalid_empty_candidate_response() -> None:
    settings = Settings(
        environment="test",
        gemini_api_key="AIzaSyFakeButNonPlaceholderKeyForUnitTest99",
    )
    provider = GeminiProvider(settings)

    class _EmptyResponse:
        candidates = []

    with pytest.raises(ProviderInvalidResponseError):
        provider._parse_response(_EmptyResponse(), latency_ms=10.0)


def test_tool_registry_validation_permissions_and_unknown_tool(db_session: Session) -> None:
    ensure_seed_data(db_session)
    pm_actor = ActorContext(
        identity="pm@resolveai.local",
        display_name="PM",
        role="product_manager",
        permissions=ROLE_PERMISSIONS["product_manager"],
    )
    viewer_actor = ActorContext(
        identity="viewer@resolveai.local",
        display_name="Viewer",
        role="viewer",
        permissions=ROLE_PERMISSIONS["viewer"],
    )
    case, conv, _ = create_case_with_initial_message(
        db_session,
        request_text="The system blocks calling customers after 7 PM.",
        title=None,
        actor=pm_actor,
    )

    registry = ToolRegistry()

    # Unknown tool rejection
    ctx = ToolRuntimeContext(
        db=db_session,
        case=case,
        conversation_id=conv.id,
        agent_run_id="run-test-1",
        actor=pm_actor,
    )
    # Create a dummy run row to satisfy FK
    from app.models import AgentRun

    db_session.add(
        AgentRun(
            id="run-test-1",
            case_id=case.id,
            conversation_id=conv.id,
            status="running",
            provider="test",
            model="test",
        )
    )
    db_session.flush()

    ok, out, _ = registry.execute(ctx=ctx, tool_name="exec_shell", raw_arguments={"cmd": "dir"})
    assert ok is False
    assert out["error"] == "UNKNOWN_TOOL"

    # Invalid argument validation
    ok, out, _ = registry.execute(
        ctx=ctx,
        tool_name="update_classification",
        raw_arguments={"classification": "not_a_real_category", "rationale": "short"},
    )
    assert ok is False
    assert out["error"] == "INVALID_TOOL_ARGUMENTS"

    # Permission enforcement
    viewer_ctx = ToolRuntimeContext(
        db=db_session,
        case=case,
        conversation_id=conv.id,
        agent_run_id="run-test-1",
        actor=viewer_actor,
    )
    ok, out, _ = registry.execute(
        ctx=viewer_ctx,
        tool_name="update_classification",
        raw_arguments={"classification": "bug", "rationale": "Attempted by viewer role"},
    )
    assert ok is False
    assert out["error"] == "PERMISSION_DENIED"

    # Sensitive argument redaction in persisted trace
    ok, out, _ = registry.execute(
        ctx=ctx,
        tool_name="search_knowledge",
        raw_arguments={"query": "7 PM calling policy", "api_key": "SUPER_SECRET_VALUE"},
    )
    assert ok is True
    assert out["results_count"] >= 1
    assert any("outbound-calling-hours-policy" == r["slug"] for r in out["results"])

    traces = db_session.query(ToolExecutionRecord).all()
    assert len(traces) == 4
    assert "SUPER_SECRET_VALUE" not in traces[-1].arguments_json


def test_workflow_state_machine_blocks_invalid_and_llm_resolved_transitions() -> None:
    with pytest.raises(InvalidStateTransitionError):
        validate_transition(
            CaseStatus.GATHERING_CONTEXT.value,
            CaseStatus.RESOLVED.value,
            initiated_by_llm=True,
        )

    with pytest.raises(InvalidStateTransitionError):
        validate_transition(
            CaseStatus.RESOLVED.value,
            CaseStatus.READY_FOR_INVESTIGATION.value,
            initiated_by_llm=False,
        )


def test_duplicate_classification_requires_existing_target_case(db_session: Session) -> None:
    ensure_seed_data(db_session)
    pm_actor = ActorContext(
        identity="pm@resolveai.local",
        display_name="PM",
        role="product_manager",
        permissions=ROLE_PERMISSIONS["product_manager"],
    )
    case, conv, _ = create_case_with_initial_message(
        db_session,
        request_text="Finance CSV export includes pending payments.",
        title=None,
        actor=pm_actor,
    )
    from app.models import AgentRun

    db_session.add(
        AgentRun(
            id="run-dup-1",
            case_id=case.id,
            conversation_id=conv.id,
            status="running",
            provider="test",
            model="test",
        )
    )
    db_session.flush()
    registry = ToolRegistry()
    ctx = ToolRuntimeContext(
        db=db_session,
        case=case,
        conversation_id=conv.id,
        agent_run_id="run-dup-1",
        actor=pm_actor,
    )

    # Search similar cases finds historical RAI-0001
    ok, sim_out, _ = registry.execute(
        ctx=ctx,
        tool_name="search_similar_cases",
        raw_arguments={"query": "finance CSV export pending payments"},
    )
    assert ok is True
    assert len(sim_out["matches"]) >= 1

    # Duplicate without duplicate_of_case_id fails
    ok, out, _ = registry.execute(
        ctx=ctx,
        tool_name="update_classification",
        raw_arguments={
            "classification": "duplicate",
            "rationale": "Matches finance export bug",
        },
    )
    assert ok is False
    assert out["error"] == "TOOL_EXECUTION_FAILED"

    # Duplicate with valid target succeeds
    target_id = sim_out["matches"][0]["case_id"]
    ok, out, _ = registry.execute(
        ctx=ctx,
        tool_name="update_classification",
        raw_arguments={
            "classification": "duplicate",
            "rationale": "Confirmed same finance export pending-payment predicate issue.",
            "duplicate_of_case_id": target_id,
            "is_provisional": False,
        },
    )
    assert ok is True
    assert out["new_classification"] == "duplicate"
