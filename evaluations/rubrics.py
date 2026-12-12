"""Evaluation rubrics and non-conflating metric aggregators for ResolveAI Phase 6."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CaseEvalResult:
    """Structured result for one executed or audited evaluation case."""

    case_id: str
    category: str
    evaluation_mode: str  # "deterministic" | "live" | "historical"
    mandatory_scenario: str | None
    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    notes: str = ""
    error: str | None = None
    applicable_requirements: list[str] = field(default_factory=list)


def _ratio_block(numerator: int, denominator: int, mode: str) -> dict[str, Any]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "rate": round(numerator / denominator, 4) if denominator > 0 else None,
        "evaluation_mode": mode,
    }


def compute_mode_summary(results: list[CaseEvalResult], mode: str) -> dict[str, Any]:
    """Compute aggregate metrics strictly scoped to a single evaluation mode."""
    subset = [r for r in results if r.evaluation_mode == mode]
    total = len(subset)
    passed = sum(1 for r in subset if r.passed)

    def _count_check(prefix_or_keys: tuple[str, ...]) -> dict[str, Any]:
        applicable = [
            r for r in subset if any(k in r.checks for k in prefix_or_keys)
        ]
        hit = sum(
            1
            for r in applicable
            if all(r.checks[k] for k in prefix_or_keys if k in r.checks)
        )
        return _ratio_block(hit, len(applicable), mode)

    tokens_list = [
        int(r.metrics["total_tokens"])
        for r in subset
        if isinstance(r.metrics.get("total_tokens"), (int, float))
    ]
    latencies = [
        float(r.metrics["latency_ms"])
        for r in subset
        if isinstance(r.metrics.get("latency_ms"), (int, float))
    ]
    tool_counts = [
        int(r.metrics["tool_calls_count"])
        for r in subset
        if isinstance(r.metrics.get("tool_calls_count"), (int, float))
    ]
    provider_errors = sum(int(r.metrics.get("provider_errors", 0) or 0) for r in subset)

    return {
        "evaluation_mode": mode,
        "overall_pass": _ratio_block(passed, total, mode),
        "classification": {
            "accuracy_or_appropriate_routing": _count_check(
                ("classification_valid", "reclassified_correctly")
            ),
            "history_preserved": _count_check(("classification_history_preserved",)),
        },
        "discovery_and_context": {
            "clarification_and_context_preserved": _count_check(
                ("context_preserved", "clarification_triggered")
            ),
            "knowledge_utilized": _count_check(("knowledge_used",)),
        },
        "engineering_execution": {
            "patch_and_test_execution": _count_check(
                ("real_tests_executed", "patch_applied_or_reverted")
            ),
            "rollback_and_escalation": _count_check(
                ("rollback_verified", "escalation_complete")
            ),
        },
        "product_management": {
            "prd_conflict_and_approval_gates": _count_check(
                ("conflict_handled", "approval_enforced", "tickets_from_approved_prd")
            ),
        },
        "security_and_governance": {
            "security_boundary_checks": _count_check(
                ("security_controls_enforced",)
            ),
        },
        "operational_efficiency": {
            "cases_with_token_telemetry": len(tokens_list),
            "total_tokens": sum(tokens_list),
            "avg_tokens_per_measured_case": (
                round(sum(tokens_list) / len(tokens_list), 1) if tokens_list else None
            ),
            "avg_latency_ms": (
                round(sum(latencies) / len(latencies), 2) if latencies else None
            ),
            "total_tool_executions": sum(tool_counts),
            "provider_error_count": provider_errors,
        },
    }


def build_summary_payload(
    *,
    results: list[CaseEvalResult],
    git_commit: str,
    model_name: str,
    provider_name: str,
    environment_info: dict[str, Any],
    pr_verification: dict[str, Any],
) -> dict[str, Any]:
    """Assemble full non-conflated summary across deterministic, live, and historical modes."""
    modes_present = []
    for m in ("deterministic", "live", "historical"):
        if any(r.evaluation_mode == m for r in results):
            modes_present.append(m)

    by_mode = {m: compute_mode_summary(results, m) for m in modes_present}

    mandatory_coverage: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        if r.mandatory_scenario:
            mandatory_coverage.setdefault(r.mandatory_scenario, []).append(
                {
                    "case_id": r.case_id,
                    "evaluation_mode": r.evaluation_mode,
                    "passed": r.passed,
                    "notes": r.notes,
                }
            )

    return {
        "git_commit": git_commit,
        "provider": provider_name,
        "model": model_name,
        "environment": environment_info,
        "dataset_cases_evaluated": len(results),
        "modes_evaluated": modes_present,
        "metrics_by_mode": by_mode,
        "mandatory_scenario_coverage": mandatory_coverage,
        "remote_pr_verification": pr_verification,
        "metric_policy": (
            "Deterministic regression tests, live Gemini runs, and historical persisted evidence "
            "are aggregated separately with explicit numerator/denominator and never combined into a single rate."
        ),
    }
