"""Phase 2 typed engineering tool schemas and handlers operating strictly on isolated workspaces."""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any, Literal

from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.models import (
    Case,
    EngineeringInvestigation,
    EngineeringReview,
    EngineeringWorkspace,
    EscalationRecord,
    Evidence,
    PatchAttempt,
    TestExecution,
)
from app.models.enums import CaseStatus, EvidenceType, VerificationStatus
from app.services.git_integration import create_isolated_fix_branch_and_commit
from app.services.workflow import validate_transition
from app.services.workspace_manager import (
    ALLOWED_TEST_COMMANDS,
    apply_changes_with_snapshot,
    compute_tree_hash,
    get_or_create_workspace,
    list_workspace_files,
    prepare_and_validate_edits,
    read_workspace_file,
    rollback_snapshot,
    run_workspace_tests,
)


# --- Typed Input Schemas ---


class InspectSandboxApiInput(BaseModel):
    endpoint: Literal[
        "/health",
        "/dashboard/summary",
        "/payments",
        "/calling/eligibility",
        "/reports/collection",
    ]
    method: Literal["GET", "POST"] = "GET"
    query_params: dict[str, str] = Field(default_factory=dict)
    json_body: dict[str, Any] | None = None


class InspectApplicationLogsInput(BaseModel):
    level: Literal["INFO", "WARNING", "ERROR"] | None = None
    component: str | None = Field(default=None, max_length=100)
    contains: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=10, ge=1, le=20)


class QuerySandboxRecordsInput(BaseModel):
    query_name: Literal["payments_by_date", "dashboard_totals_breakdown", "account_summary"]
    target_date: str | None = Field(default="2026-12-11", max_length=10)
    status_filter: str | None = Field(default=None, max_length=24)


class ListSandboxFilesInput(BaseModel):
    include_tests: bool = Field(default=True)


class ReadSandboxSourceInput(BaseModel):
    file_path: str = Field(min_length=3, max_length=255)
    start_line: int = Field(default=1, ge=1)
    end_line: int | None = Field(default=None, ge=1)


class ReproduceIssueInput(BaseModel):
    expected_behaviour: str = Field(min_length=5, max_length=1000)
    verification_target: Literal[
        "sandbox_pytest_dashboard",
        "sandbox_pytest_reports",
        "sandbox_pytest_calling",
        "sandbox_pytest_all",
        "api_dashboard_summary",
    ] = "sandbox_pytest_dashboard"
    target_date: str | None = Field(default="2026-12-11", max_length=10)


class RecordRootCauseInput(BaseModel):
    expected_behaviour: str = Field(min_length=5, max_length=1000)
    actual_behaviour: str = Field(min_length=5, max_length=1000)
    root_cause_hypothesis: str = Field(min_length=10, max_length=2000)
    investigation_summary: str = Field(min_length=10, max_length=2000)
    supporting_evidence_ids: list[str] = Field(min_length=1)


class FileEditSpec(BaseModel):
    file_path: str = Field(min_length=3, max_length=255)
    target: str = Field(min_length=1, max_length=8000)
    replacement: str = Field(max_length=8000)


class ProposePatchInput(BaseModel):
    edits: list[FileEditSpec] = Field(min_length=1, max_length=5)
    rationale: str = Field(min_length=10, max_length=2000)
    expected_impact: str = Field(min_length=5, max_length=1000)
    supporting_evidence_ids: list[str] = Field(min_length=1)


class ApplySandboxPatchInput(BaseModel):
    patch_id: str = Field(min_length=8, max_length=36)


class RunSandboxTestsInput(BaseModel):
    command_identifier: Literal[
        "sandbox_pytest_all",
        "sandbox_pytest_dashboard",
        "sandbox_pytest_reports",
        "sandbox_pytest_calling",
        "sandbox_pytest_payments",
    ] = "sandbox_pytest_all"
    patch_id: str | None = Field(default=None, max_length=36)


class RollbackPatchInput(BaseModel):
    patch_id: str = Field(min_length=8, max_length=36)
    reason: str = Field(min_length=5, max_length=500)


class RequestEngineeringReviewInput(BaseModel):
    patch_id: str = Field(min_length=8, max_length=36)
    summary: str = Field(min_length=10, max_length=2000)


class EscalateInvestigationInput(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)
    business_impact: str = Field(min_length=5, max_length=1000)
    reproduction_steps: str = Field(min_length=10, max_length=2000)
    test_failure_summary: str = Field(min_length=5, max_length=2000)
    remaining_uncertainties: str = Field(min_length=5, max_length=1000)
    recommended_actions: str = Field(min_length=10, max_length=2000)
    evidence_ids: list[str] = Field(min_length=1)


# --- Helpers ---


def _get_settings_from_ctx(ctx: Any) -> Settings:
    return getattr(ctx, "settings", None) or get_settings()


def _get_or_create_investigation(
    db: Session, case: Case, ws: EngineeringWorkspace
) -> EngineeringInvestigation:
    inv = (
        db.query(EngineeringInvestigation)
        .filter(EngineeringInvestigation.case_id == case.id)
        .order_by(EngineeringInvestigation.created_at.desc())
        .first()
    )
    if inv is None:
        inv = EngineeringInvestigation(
            case_id=case.id,
            workspace_id=ws.id,
            status="investigating",
            reproduction_status="not_attempted",
        )
        db.add(inv)
        db.flush()
    elif not inv.workspace_id:
        inv.workspace_id = ws.id
    return inv


def _load_workspace_sandbox_app(ws: EngineeringWorkspace) -> Any:
    """
    Dynamically load `sandbox.collection_app.api.create_sandbox_app` from inside
    the isolated workspace so API inspections execute the workspace's own code.
    """
    ws_root = Path(ws.workspace_path)
    ws_sandbox = ws_root / "sandbox"

    # Temporarily purge cached `sandbox` modules so we load from ws_root cleanly
    stale = [k for k in sys.modules if k == "sandbox" or k.startswith("sandbox.")]
    saved_modules = {k: sys.modules.pop(k) for k in stale}
    sys.path.insert(0, str(ws_root))
    try:
        api_path = ws_sandbox / "collection_app" / "api.py"
        spec = importlib.util.spec_from_file_location("sandbox.collection_app.api", api_path)
        if spec is None or spec.loader is None:
            raise RuntimeError("Unable to load sandbox API module from workspace")
        mod = importlib.import_module("sandbox.collection_app.api")
        return mod.create_sandbox_app(ws_sandbox)
    finally:
        if str(ws_root) in sys.path:
            sys.path.remove(str(ws_root))
        for k in [m for m in sys.modules if m == "sandbox" or m.startswith("sandbox.")]:
            sys.modules.pop(k, None)
        sys.modules.update(saved_modules)


def _record_tool_evidence(
    db: Session,
    *,
    case: Case,
    evidence_type: EvidenceType,
    source: str,
    content: str,
    provenance: str,
    verification: VerificationStatus,
) -> str:
    ev = Evidence(
        case_id=case.id,
        evidence_type=evidence_type.value,
        source=source,
        content=content[:3900],
        provenance=provenance,
        verification_status=verification.value,
    )
    db.add(ev)
    db.flush()
    return ev.id


def _transition_case_if_allowed(case: Case, target: CaseStatus) -> None:
    if case.status == target.value:
        return
    validated = validate_transition(case.status, target.value, initiated_by_llm=True)
    case.status = validated.value


# --- Tool Handlers ---


def handle_inspect_sandbox_api(ctx: Any, args: InspectSandboxApiInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    inv = _get_or_create_investigation(ctx.db, ctx.case, ws)
    _transition_case_if_allowed(ctx.case, CaseStatus.INVESTIGATING)

    sandbox_app = _load_workspace_sandbox_app(ws)
    with TestClient(sandbox_app) as client:
        if args.method == "GET":
            res = client.get(args.endpoint, params=args.query_params)
        else:
            res = client.post(args.endpoint, params=args.query_params, json=args.json_body or {})

    try:
        body: Any = res.json()
    except Exception:
        body = res.text[:800]

    # Bound rows list so tool output stays compact while full API record lives in DB evidence
    if isinstance(body, dict) and isinstance(body.get("items"), list) and len(body["items"]) > 6:
        body = {**body, "items": body["items"][:6], "items_truncated": True, "total_items": len(body["items"])}
    if isinstance(body, dict) and isinstance(body.get("rows"), list) and len(body["rows"]) > 6:
        body = {**body, "rows": body["rows"][:6], "rows_truncated": True, "total_rows": len(body["rows"])}

    ev_id = _record_tool_evidence(
        ctx.db,
        case=ctx.case,
        evidence_type=EvidenceType.TOOL_OBSERVATION,
        source=f"sandbox_api:{args.method} {args.endpoint}",
        content=json.dumps({"status_code": res.status_code, "body": body}, default=str),
        provenance=f"isolated_workspace:{ws.id}",
        verification=VerificationStatus.TOOL_VERIFIED,
    )
    return {
        "workspace_id": ws.id,
        "investigation_id": inv.id,
        "endpoint": args.endpoint,
        "status_code": res.status_code,
        "response": body,
        "evidence_id": ev_id,
    }


def handle_inspect_application_logs(ctx: Any, args: InspectApplicationLogsInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    ws_sandbox = Path(ws.workspace_path) / "sandbox"

    from sandbox.collection_app.config import get_sandbox_config
    from sandbox.collection_app.logger import read_sandbox_logs

    cfg = get_sandbox_config(ws_sandbox)
    entries = read_sandbox_logs(
        cfg.log_path,
        level=args.level,
        component=args.component,
        contains=args.contains,
        limit=args.limit,
    )
    compact_entries = [
        {**e, "message": str(e.get("message", ""))[:180]} if isinstance(e, dict) else e
        for e in entries
    ]
    return {
        "workspace_id": ws.id,
        "log_file": "data/sandbox_app.log",
        "entries_count": len(compact_entries),
        "entries": compact_entries,
    }


def handle_query_sandbox_records(ctx: Any, args: QuerySandboxRecordsInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    ws_sandbox = Path(ws.workspace_path) / "sandbox"
    _transition_case_if_allowed(ctx.case, CaseStatus.INVESTIGATING)

    from sandbox.collection_app.config import get_sandbox_config
    from sandbox.collection_app.database import create_sandbox_engine, init_and_seed_sandbox
    from sandbox.collection_app.models import CustomerAccount, PaymentRecord, paise_to_inr

    init_and_seed_sandbox(ws_sandbox, reset=False)
    cfg = get_sandbox_config(ws_sandbox)
    engine = create_sandbox_engine(cfg.db_path)
    try:
        SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
        with SessionLocal() as sdb:
            if args.query_name == "payments_by_date":
                q = sdb.query(PaymentRecord, CustomerAccount).join(
                    CustomerAccount, PaymentRecord.account_id == CustomerAccount.id
                )
                if args.target_date:
                    q = q.filter(PaymentRecord.transaction_date == args.target_date)
                if args.status_filter:
                    q = q.filter(PaymentRecord.status == args.status_filter)
                rows = q.order_by(PaymentRecord.payment_ref.asc()).all()
                records = [
                    {
                        "payment_ref": p.payment_ref,
                        "account_ref": a.account_ref,
                        "amount_paise": p.amount_paise,
                        "amount_inr": str(paise_to_inr(p.amount_paise)),
                        "status": p.status,
                        "method": p.payment_method,
                        "date": p.transaction_date,
                        "reversal_reason": p.reversal_reason,
                    }
                    for p, a in rows
                ]
                result: dict[str, Any] = {"query": args.query_name, "count": len(records), "records": records}

            elif args.query_name == "dashboard_totals_breakdown":
                q = sdb.query(PaymentRecord)
                if args.target_date:
                    q = q.filter(PaymentRecord.transaction_date == args.target_date)
                rows = q.all()
                by_status: dict[str, dict[str, Any]] = {}
                for r in rows:
                    bucket = by_status.setdefault(r.status, {"count": 0, "amount_paise": 0})
                    bucket["count"] += 1
                    bucket["amount_paise"] += r.amount_paise
                for bucket in by_status.values():
                    bucket["amount_inr"] = str(paise_to_inr(bucket["amount_paise"]))
                result = {
                    "query": args.query_name,
                    "target_date": args.target_date,
                    "breakdown_by_status": by_status,
                }

            else:  # account_summary
                accounts = sdb.query(CustomerAccount).order_by(CustomerAccount.account_ref.asc()).all()
                result = {
                    "query": args.query_name,
                    "accounts": [
                        {
                            "account_ref": a.account_ref,
                            "segment": a.segment,
                            "delinquent_principal_inr": str(paise_to_inr(a.delinquent_principal_paise)),
                            "timezone": a.timezone,
                        }
                        for a in accounts
                    ],
                }
    finally:
        engine.dispose()

    ev_id = _record_tool_evidence(
        ctx.db,
        case=ctx.case,
        evidence_type=EvidenceType.TOOL_OBSERVATION,
        source=f"sandbox_db:{args.query_name}",
        content=json.dumps(result, default=str),
        provenance=f"isolated_workspace:{ws.id}",
        verification=VerificationStatus.TOOL_VERIFIED,
    )
    compact_result = dict(result)
    if isinstance(compact_result.get("records"), list) and len(compact_result["records"]) > 6:
        compact_result["records"] = compact_result["records"][:6]
        compact_result["records_truncated"] = True
    if isinstance(compact_result.get("accounts"), list) and len(compact_result["accounts"]) > 6:
        compact_result["accounts"] = compact_result["accounts"][:6]
        compact_result["accounts_truncated"] = True
    return {**compact_result, "evidence_id": ev_id}


def handle_list_sandbox_files(ctx: Any, args: ListSandboxFilesInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    files = list_workspace_files(ws)
    if not args.include_tests:
        files = [f for f in files if not f["path"].startswith("tests/")]
    return {
        "workspace_id": ws.id,
        "baseline_hash": ws.baseline_hash,
        "current_hash": ws.current_hash,
        "files": files,
    }


def handle_read_sandbox_source(ctx: Any, args: ReadSandboxSourceInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    data = read_workspace_file(
        ws,
        args.file_path,
        max_bytes=settings.sandbox_max_file_bytes,
        start_line=args.start_line,
        end_line=args.end_line,
    )
    return {"workspace_id": ws.id, **data}


def handle_reproduce_issue(ctx: Any, args: ReproduceIssueInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    inv = _get_or_create_investigation(ctx.db, ctx.case, ws)
    _transition_case_if_allowed(ctx.case, CaseStatus.INVESTIGATING)

    if args.verification_target == "api_dashboard_summary":
        api_res = handle_inspect_sandbox_api(
            ctx,
            InspectSandboxApiInput(
                endpoint="/dashboard/summary",
                method="GET",
                query_params={"date": args.target_date or "2026-12-11"},
            ),
        )
        summary = api_res["response"]
        inv.expected_behaviour = args.expected_behaviour
        inv.actual_behaviour = (
            f"Dashboard API returned daily_collected_inr={summary.get('daily_collected_inr')} "
            f"(successful_payment_count={summary.get('successful_payment_count')}), "
            f"while reversed_payment_inr={summary.get('reversed_payment_inr')}."
        )
        inv.reproduction_status = "reproduced"
        inv.status = "reproduced"
        _transition_case_if_allowed(ctx.case, CaseStatus.REPRODUCED)
        return {
            "investigation_id": inv.id,
            "reproduction_status": "reproduced",
            "expected_behaviour": inv.expected_behaviour,
            "actual_behaviour": inv.actual_behaviour,
            "evidence_id": api_res["evidence_id"],
        }

    test_res = run_workspace_tests(
        ws=ws,
        command_identifier=args.verification_target,
        settings=settings,
    )
    test_row = TestExecution(
        investigation_id=inv.id,
        case_id=ctx.case.id,
        patch_attempt_id=None,
        target_type="baseline",
        command_identifier=test_res.command_identifier,
        exit_code=test_res.exit_code,
        stdout=test_res.stdout,
        stderr=test_res.stderr,
        passed_count=test_res.passed_count,
        failed_count=test_res.failed_count,
        error_count=test_res.error_count,
        skipped_count=test_res.skipped_count,
        duration_ms=test_res.duration_ms,
        timed_out=test_res.timed_out,
        execution_environment=test_res.execution_environment,
        fault_injection_active=test_res.fault_injection_active,
    )
    ctx.db.add(test_row)
    ctx.db.flush()

    reproduced = test_res.exit_code != 0
    inv.expected_behaviour = args.expected_behaviour
    inv.actual_behaviour = (
        f"Baseline test `{test_res.command_identifier}` exited with code {test_res.exit_code} "
        f"(passed={test_res.passed_count}, failed={test_res.failed_count})."
    )
    inv.reproduction_status = "reproduced" if reproduced else "not_reproduced"
    if reproduced:
        inv.status = "reproduced"
        _transition_case_if_allowed(ctx.case, CaseStatus.REPRODUCED)

    ev_id = _record_tool_evidence(
        ctx.db,
        case=ctx.case,
        evidence_type=EvidenceType.TOOL_OBSERVATION,
        source=f"baseline_test:{test_res.command_identifier}",
        content=f"exit_code={test_res.exit_code}\n{test_res.stdout[-2500:]}",
        provenance=f"execution_env:{test_res.execution_environment}",
        verification=VerificationStatus.TOOL_VERIFIED,
    )
    return {
        "investigation_id": inv.id,
        "test_execution_id": test_row.id,
        "reproduction_status": inv.reproduction_status,
        "exit_code": test_res.exit_code,
        "passed_count": test_res.passed_count,
        "failed_count": test_res.failed_count,
        "execution_environment": test_res.execution_environment,
        "output_excerpt": test_res.stdout[-900:],
        "evidence_id": ev_id,
    }


def handle_record_root_cause(ctx: Any, args: RecordRootCauseInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    inv = _get_or_create_investigation(ctx.db, ctx.case, ws)

    found = (
        ctx.db.query(Evidence.id)
        .filter(Evidence.case_id == ctx.case.id, Evidence.id.in_(args.supporting_evidence_ids))
        .all()
    )
    if len(found) != len(set(args.supporting_evidence_ids)):
        raise ValueError("All supporting_evidence_ids must belong to the current case")

    inv.expected_behaviour = args.expected_behaviour
    inv.actual_behaviour = args.actual_behaviour
    inv.root_cause_hypothesis = args.root_cause_hypothesis
    inv.investigation_summary = args.investigation_summary
    inv.supporting_evidence_ids_json = json.dumps(args.supporting_evidence_ids)
    ctx.db.flush()

    return {
        "investigation_id": inv.id,
        "root_cause_hypothesis": inv.root_cause_hypothesis,
        "supporting_evidence_count": len(args.supporting_evidence_ids),
    }


def handle_propose_patch(ctx: Any, args: ProposePatchInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    inv = _get_or_create_investigation(ctx.db, ctx.case, ws)

    # Check attempt budget
    prior_attempts = (
        ctx.db.query(PatchAttempt)
        .filter(
            PatchAttempt.investigation_id == inv.id,
            PatchAttempt.validation_status == "validated",
        )
        .all()
    )
    if len(prior_attempts) >= settings.sandbox_max_patch_attempts:
        raise ValueError(
            f"Maximum candidate patch attempts ({settings.sandbox_max_patch_attempts}) reached. "
            "Escalate the investigation with evidence instead of proposing further patches."
        )

    # Validate supporting evidence belongs to case
    found_ev = (
        ctx.db.query(Evidence.id)
        .filter(Evidence.case_id == ctx.case.id, Evidence.id.in_(args.supporting_evidence_ids))
        .all()
    )
    if len(found_ev) != len(set(args.supporting_evidence_ids)):
        raise ValueError("supporting_evidence_ids must reference existing evidence on this case")

    edits_dicts = [e.model_dump() for e in args.edits]
    _file_changes, unified_diff, affected_files = prepare_and_validate_edits(
        ws=ws, edits=edits_dicts, settings=settings
    )
    patch_sig = hashlib.sha256(unified_diff.strip().encode("utf-8")).hexdigest()

    # Prevent repeating identical unsuccessful patches
    duplicate = (
        ctx.db.query(PatchAttempt)
        .filter(
            PatchAttempt.investigation_id == inv.id,
            PatchAttempt.patch_signature == patch_sig,
        )
        .first()
    )
    if duplicate is not None:
        raise ValueError(
            f"Identical patch (attempt #{duplicate.attempt_number}) was already proposed/tested. "
            "Reconsider root cause or escalate."
        )

    attempt_num = len(prior_attempts) + 1
    patch = PatchAttempt(
        investigation_id=inv.id,
        case_id=ctx.case.id,
        attempt_number=attempt_num,
        baseline_hash=ws.current_hash,
        proposed_diff=unified_diff,
        patch_signature=patch_sig,
        rationale=args.rationale,
        expected_impact=args.expected_impact,
        supporting_evidence_ids_json=json.dumps(args.supporting_evidence_ids),
        affected_files_json=json.dumps(affected_files),
        validation_status="validated",
        application_status="not_applied",
        rollback_status="not_needed",
    )
    ctx.db.add(patch)
    # Persist exact edits inside metadata file under workspace (not exposed to tampering)
    ws_meta_dir = Path(ws.workspace_path) / ".pending_patches"
    ws_meta_dir.mkdir(parents=True, exist_ok=True)
    ctx.db.flush()
    (ws_meta_dir / f"{patch.id}.json").write_text(json.dumps(edits_dicts), encoding="utf-8")

    inv.patch_attempts_count = attempt_num
    inv.status = "patch_proposed"
    _transition_case_if_allowed(ctx.case, CaseStatus.PATCH_PROPOSED)
    ctx.db.flush()

    return {
        "patch_id": patch.id,
        "attempt_number": attempt_num,
        "max_attempts": settings.sandbox_max_patch_attempts,
        "affected_files": affected_files,
        "validation_status": "validated",
        "proposed_diff": unified_diff,
    }


def handle_apply_sandbox_patch(ctx: Any, args: ApplySandboxPatchInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    patch = (
        ctx.db.query(PatchAttempt)
        .filter(PatchAttempt.id == args.patch_id, PatchAttempt.case_id == ctx.case.id)
        .one_or_none()
    )
    if patch is None:
        raise ValueError(f"Patch '{args.patch_id}' not found on this case")
    if patch.validation_status != "validated":
        raise ValueError("Patch failed validation and cannot be applied")
    if patch.application_status == "applied":
        raise ValueError("Patch is already applied")

    edits_file = Path(ws.workspace_path) / ".pending_patches" / f"{patch.id}.json"
    if not edits_file.exists():
        raise ValueError("Validated patch payload is missing from workspace")
    edits = json.loads(edits_file.read_text(encoding="utf-8"))

    file_changes, _diff, _files = prepare_and_validate_edits(
        ws=ws, edits=edits, settings=settings
    )
    pre_hash, post_hash = apply_changes_with_snapshot(
        ws=ws, patch_id=patch.id, file_changes=file_changes
    )
    patch.pre_patch_hash = pre_hash
    patch.application_status = "applied"
    ctx.db.flush()

    return {
        "patch_id": patch.id,
        "application_status": "applied",
        "pre_patch_hash": pre_hash,
        "post_patch_hash": post_hash,
    }


def handle_run_sandbox_tests(ctx: Any, args: RunSandboxTestsInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    inv = _get_or_create_investigation(ctx.db, ctx.case, ws)

    patch: PatchAttempt | None = None
    if args.patch_id:
        patch = (
            ctx.db.query(PatchAttempt)
            .filter(PatchAttempt.id == args.patch_id, PatchAttempt.case_id == ctx.case.id)
            .one_or_none()
        )
        if patch is None:
            raise ValueError(f"Patch '{args.patch_id}' not found on this case")
    else:
        patch = (
            ctx.db.query(PatchAttempt)
            .filter(
                PatchAttempt.investigation_id == inv.id,
                PatchAttempt.application_status == "applied",
            )
            .order_by(PatchAttempt.attempt_number.desc())
            .first()
        )

    _transition_case_if_allowed(ctx.case, CaseStatus.TESTING)
    test_res = run_workspace_tests(
        ws=ws,
        command_identifier=args.command_identifier,
        settings=settings,
    )

    test_row = TestExecution(
        investigation_id=inv.id,
        case_id=ctx.case.id,
        patch_attempt_id=patch.id if patch else None,
        target_type="candidate_patch" if patch else "baseline",
        command_identifier=test_res.command_identifier,
        exit_code=test_res.exit_code,
        stdout=test_res.stdout,
        stderr=test_res.stderr,
        passed_count=test_res.passed_count,
        failed_count=test_res.failed_count,
        error_count=test_res.error_count,
        skipped_count=test_res.skipped_count,
        duration_ms=test_res.duration_ms,
        timed_out=test_res.timed_out,
        execution_environment=test_res.execution_environment,
        fault_injection_active=test_res.fault_injection_active,
    )
    ctx.db.add(test_row)
    ctx.db.flush()

    tests_passed = test_res.exit_code == 0 and not test_res.timed_out
    rollback_verified: bool | None = None

    if not tests_passed and patch is not None and patch.application_status == "applied":
        # Mandatory failed-test recovery: automatic workspace rollback and hash check
        pre_hash = patch.pre_patch_hash or ws.baseline_hash
        ok_rb, restored_hash = rollback_snapshot(
            ws=ws, patch_id=patch.id, expected_pre_hash=pre_hash
        )
        patch.application_status = "reverted"
        patch.rollback_status = "rolled_back" if ok_rb else "rollback_failed"
        patch.post_rollback_hash = restored_hash
        rollback_verified = ok_rb
        inv.status = "test_failed"
        _transition_case_if_allowed(ctx.case, CaseStatus.TEST_FAILED)
    elif tests_passed:
        inv.status = "tests_passed"
        if patch is not None and patch.attempt_number > 1:
            _transition_case_if_allowed(ctx.case, CaseStatus.TESTING)

    ev_id = _record_tool_evidence(
        ctx.db,
        case=ctx.case,
        evidence_type=EvidenceType.TOOL_OBSERVATION,
        source=f"sandbox_test:{test_res.command_identifier}",
        content=(
            f"exit_code={test_res.exit_code}, passed={test_res.passed_count}, "
            f"failed={test_res.failed_count}, timed_out={test_res.timed_out}\n"
            f"{test_res.stdout[-2000:]}"
        ),
        provenance=f"execution_env:{test_res.execution_environment}",
        verification=VerificationStatus.TOOL_VERIFIED,
    )

    remaining_attempts = max(0, settings.sandbox_max_patch_attempts - inv.patch_attempts_count)
    return {
        "test_execution_id": test_row.id,
        "command_identifier": test_res.command_identifier,
        "tests_passed": tests_passed,
        "exit_code": test_res.exit_code,
        "passed_count": test_res.passed_count,
        "failed_count": test_res.failed_count,
        "timed_out": test_res.timed_out,
        "duration_ms": test_res.duration_ms,
        "execution_environment": test_res.execution_environment,
        "fault_injection_active": test_res.fault_injection_active,
        "rollback_performed": rollback_verified is not None,
        "rollback_verified": rollback_verified,
        "remaining_patch_attempts": remaining_attempts,
        "output_excerpt": test_res.stdout[-900:],
        "stderr_excerpt": test_res.stderr[-500:],
        "evidence_id": ev_id,
    }


def handle_rollback_patch(ctx: Any, args: RollbackPatchInput) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    patch = (
        ctx.db.query(PatchAttempt)
        .filter(PatchAttempt.id == args.patch_id, PatchAttempt.case_id == ctx.case.id)
        .one_or_none()
    )
    if patch is None:
        raise ValueError(f"Patch '{args.patch_id}' not found")
    if patch.application_status != "applied":
        return {
            "patch_id": patch.id,
            "rollback_status": patch.rollback_status,
            "message": "Patch is not currently applied",
        }

    pre_hash = patch.pre_patch_hash or ws.baseline_hash
    ok_rb, restored_hash = rollback_snapshot(
        ws=ws, patch_id=patch.id, expected_pre_hash=pre_hash
    )
    patch.application_status = "reverted"
    patch.rollback_status = "rolled_back" if ok_rb else "rollback_failed"
    patch.post_rollback_hash = restored_hash
    ctx.db.flush()
    return {
        "patch_id": patch.id,
        "rollback_verified": ok_rb,
        "rollback_status": patch.rollback_status,
        "restored_hash": restored_hash,
        "reason": args.reason,
    }


def handle_request_engineering_review(
    ctx: Any, args: RequestEngineeringReviewInput
) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    inv = _get_or_create_investigation(ctx.db, ctx.case, ws)

    patch = (
        ctx.db.query(PatchAttempt)
        .filter(PatchAttempt.id == args.patch_id, PatchAttempt.case_id == ctx.case.id)
        .one_or_none()
    )
    if patch is None:
        raise ValueError(f"Patch '{args.patch_id}' not found on this case")
    if patch.application_status != "applied":
        raise ValueError("Only an applied patch with passing tests can be submitted for review")

    latest_test = (
        ctx.db.query(TestExecution)
        .filter(
            TestExecution.patch_attempt_id == patch.id,
            TestExecution.target_type == "candidate_patch",
        )
        .order_by(TestExecution.created_at.desc())
        .first()
    )
    if latest_test is None or latest_test.exit_code != 0 or latest_test.timed_out:
        raise ValueError(
            "Cannot request engineering review: full passing test execution is required for this patch"
        )

    branch_res = create_isolated_fix_branch_and_commit(
        case=ctx.case, ws=ws, patch=patch, settings=settings
    )

    review = EngineeringReview(
        investigation_id=inv.id,
        case_id=ctx.case.id,
        patch_attempt_id=patch.id,
        approval_status="pending",
        decision_notes=args.summary,
        git_branch=branch_res.branch_name,
        commit_sha=branch_res.commit_sha,
        git_diff=branch_res.git_diff,
        integration_status="review_pending",
    )
    ctx.db.add(review)
    inv.status = "awaiting_engineering_review"
    _transition_case_if_allowed(ctx.case, CaseStatus.AWAITING_ENGINEERING_REVIEW)
    ctx.db.flush()

    return {
        "review_id": review.id,
        "approval_status": review.approval_status,
        "git_branch": review.git_branch,
        "commit_sha": review.commit_sha,
        "committed_files": branch_res.committed_files,
        "case_status": ctx.case.status,
    }


def handle_escalate_investigation(
    ctx: Any, args: EscalateInvestigationInput
) -> dict[str, Any]:
    settings = _get_settings_from_ctx(ctx)
    ws = get_or_create_workspace(ctx.db, case=ctx.case, settings=settings)
    inv = _get_or_create_investigation(ctx.db, ctx.case, ws)

    found_ev = (
        ctx.db.query(Evidence.id)
        .filter(Evidence.case_id == ctx.case.id, Evidence.id.in_(args.evidence_ids))
        .all()
    )
    if len(found_ev) != len(set(args.evidence_ids)):
        raise ValueError("All escalation evidence_ids must exist on the current case")

    # Safety: rollback any lingering applied patch if tests did not pass
    applied_patches = (
        ctx.db.query(PatchAttempt)
        .filter(
            PatchAttempt.investigation_id == inv.id,
            PatchAttempt.application_status == "applied",
        )
        .all()
    )
    for p in applied_patches:
        latest_t = (
            ctx.db.query(TestExecution)
            .filter(TestExecution.patch_attempt_id == p.id)
            .order_by(TestExecution.created_at.desc())
            .first()
        )
        if latest_t is None or latest_t.exit_code != 0:
            ok_rb, restored_hash = rollback_snapshot(
                ws=ws, patch_id=p.id, expected_pre_hash=p.pre_patch_hash or ws.baseline_hash
            )
            p.application_status = "reverted"
            p.rollback_status = "rolled_back" if ok_rb else "rollback_failed"
            p.post_rollback_hash = restored_hash

    attempted_ids = [
        p.id
        for p in ctx.db.query(PatchAttempt)
        .filter(PatchAttempt.investigation_id == inv.id)
        .order_by(PatchAttempt.attempt_number.asc())
        .all()
    ]

    esc = EscalationRecord(
        case_id=ctx.case.id,
        investigation_id=inv.id,
        reason=args.reason,
        business_impact=args.business_impact,
        reproduction_steps=args.reproduction_steps,
        evidence_ids_json=json.dumps(args.evidence_ids),
        attempted_patch_ids_json=json.dumps(attempted_ids),
        test_failure_summary=args.test_failure_summary,
        remaining_uncertainties=args.remaining_uncertainties,
        recommended_actions=args.recommended_actions,
        status="open",
    )
    ctx.db.add(esc)
    inv.status = "escalated"
    _transition_case_if_allowed(ctx.case, CaseStatus.ESCALATED)
    ctx.db.flush()

    return {
        "escalation_id": esc.id,
        "case_status": ctx.case.status,
        "attempted_patches_count": len(attempted_ids),
        "evidence_count": len(args.evidence_ids),
    }
