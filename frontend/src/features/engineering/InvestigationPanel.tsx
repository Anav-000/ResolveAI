import { useState } from "react";
import {
  AlertOctagon,
  CheckCircle2,
  ExternalLink,
  FlaskConical,
  GitBranch,
  GitCommitHorizontal,
  Play,
  RotateCcw,
  ShieldAlert,
  Terminal,
  XCircle,
} from "lucide-react";
import { DiffViewer } from "../../components/DiffViewer";
import {
  decideEngineeringReview,
  startEngineeringInvestigation,
  toggleWorkspaceFaultInjection,
} from "../../services/casesApi";
import type {
  CaseDetailData,
  EngineeringInvestigationData,
  EngineeringWorkspaceData,
} from "../../types/api";

interface InvestigationPanelProps {
  detail: CaseDetailData;
  busy: boolean;
  onRefresh: () => Promise<void>;
  onError: (code: string, message: string) => void;
}

export function InvestigationPanel({
  detail,
  busy,
  onRefresh,
  onError,
}: InvestigationPanelProps) {
  const [working, setWorking] = useState<boolean>(false);
  const [reviewNotes, setReviewNotes] = useState<string>("");

  const caseData = detail.case;
  const ws: EngineeringWorkspaceData | null = detail.engineering_workspace;
  const inv: EngineeringInvestigationData | null = detail.engineering_investigation;

  const isDisabled = busy || working;

  async function handleStartOrResume() {
    if (isDisabled) return;
    setWorking(true);
    try {
      await startEngineeringInvestigation(caseData.id);
      await onRefresh();
    } catch (err) {
      const typed = err as Error & { code?: string };
      onError(typed.code ?? "INVESTIGATION_FAILED", typed.message);
      await onRefresh();
    } finally {
      setWorking(false);
    }
  }

  async function handleReviewDecision(
    reviewId: string,
    decision: "approved" | "rejected"
  ) {
    if (isDisabled) return;
    setWorking(true);
    try {
      await decideEngineeringReview(caseData.id, reviewId, {
        decision,
        notes: reviewNotes.trim() || undefined,
        create_pr: decision === "approved",
      });
      setReviewNotes("");
      await onRefresh();
    } catch (err) {
      const typed = err as Error & { code?: string };
      onError(typed.code ?? "REVIEW_DECISION_FAILED", typed.message);
      await onRefresh();
    } finally {
      setWorking(false);
    }
  }

  async function handleToggleFaultInjection() {
    if (isDisabled) return;
    setWorking(true);
    try {
      await toggleWorkspaceFaultInjection(caseData.id, !(ws?.fault_injection_enabled ?? false));
      await onRefresh();
    } catch (err) {
      const typed = err as Error & { code?: string };
      onError(typed.code ?? "FAULT_INJECTION_FAILED", typed.message);
    } finally {
      setWorking(false);
    }
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
      <div className="flex flex-col gap-3 border-b border-slate-100 pb-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <FlaskConical className="h-4 w-4 text-indigo-600" />
            Engineering Investigation &amp; Sandbox Patching
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Isolated per-case workspace • AST-validated patching • Real containerised pytest execution
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleToggleFaultInjection()}
            disabled={isDisabled}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition ${
              ws?.fault_injection_enabled
                ? "border-amber-300 bg-amber-50 text-amber-900"
                : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
            }`}
            title="Evaluation-only controlled failure toggle for testing rollback and escalation"
          >
            <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
            {ws?.fault_injection_enabled
              ? "Eval Fault Injection: ON"
              : "Eval Fault Injection: OFF"}
          </button>

          <button
            type="button"
            onClick={() => void handleStartOrResume()}
            disabled={isDisabled}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {working
              ? "Investigating..."
              : inv
                ? "Resume Investigation"
                : "Start Investigation"}
          </button>
        </div>
      </div>

      {ws && (
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs flex flex-wrap items-center justify-between gap-2">
          <div className="text-slate-600">
            <span>Workspace ID:</span>{" "}
            <span className="font-mono font-semibold text-slate-900">{ws.id.slice(0, 8)}</span>{" "}
            <span className="mx-2 text-slate-300">|</span>
            <span>Baseline Hash:</span>{" "}
            <span className="font-mono text-slate-800">{ws.baseline_hash.slice(0, 12)}</span>
            <span className="mx-2 text-slate-300">|</span>
            <span>Current Hash:</span>{" "}
            <span className="font-mono text-slate-800">{ws.current_hash.slice(0, 12)}</span>
          </div>
          {ws.fault_injection_enabled && (
            <span className="rounded border border-amber-300 bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
              EVALUATION_ONLY_FAULT_INJECTION ACTIVE
            </span>
          )}
        </div>
      )}

      {!inv ? (
        <p className="text-xs text-slate-500">
          No engineering investigation started yet. Click{" "}
          <span className="font-semibold text-slate-700">Start Investigation</span> to create an
          isolated sandbox workspace and run autonomous reproduction, root-cause analysis, and
          regression testing.
        </p>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 text-xs space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-800">
                  Tool-Verified Reproduction
                </span>
                <span className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-[10px] text-slate-700">
                  reproduction: {inv.reproduction_status}
                </span>
              </div>
              <p className="text-slate-700">
                <span className="font-medium text-slate-500">Expected:</span>{" "}
                {inv.expected_behaviour ?? "Pending"}
              </p>
              <p className="text-slate-700">
                <span className="font-medium text-slate-500">Actual:</span>{" "}
                {inv.actual_behaviour ?? "Pending"}
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 text-xs space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-800">
                  AI Root-Cause Hypothesis (Requires Test Verification)
                </span>
                <span className="rounded border border-indigo-200 bg-indigo-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-indigo-700">
                  {inv.status}
                </span>
              </div>
              <p className="text-slate-700">
                {inv.root_cause_hypothesis ?? "Root cause hypothesis not recorded yet."}
              </p>
              {inv.investigation_summary && (
                <p className="text-slate-500">{inv.investigation_summary}</p>
              )}
            </div>
          </div>

          {inv.patch_attempts.length > 0 && (
            <div className="space-y-2.5">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Candidate Patch Attempts ({inv.patch_attempts.length})
              </h4>
              {inv.patch_attempts.map((patch) => (
                <div
                  key={patch.id}
                  className="rounded-lg border border-slate-200 bg-slate-50/50 p-3.5 text-xs space-y-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">
                      Attempt #{patch.attempt_number} — {patch.affected_files.join(", ")}
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      <span className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-[10px] text-slate-700">
                        validation: {patch.validation_status}
                      </span>
                      <span className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-[10px] text-slate-700">
                        app: {patch.application_status}
                      </span>
                      {patch.rollback_status !== "not_needed" && (
                        <span className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-800">
                          <RotateCcw className="h-3 w-3" />
                          {patch.rollback_status}
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="text-slate-700">{patch.rationale}</p>
                  <DiffViewer diff={patch.proposed_diff} />
                </div>
              ))}
            </div>
          )}

          {inv.test_executions.length > 0 && (
            <div className="space-y-2.5">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-600">
                <Terminal className="h-3.5 w-3.5 text-indigo-600" />
                Real Regression Test Executions ({inv.test_executions.length})
              </h4>
              {inv.test_executions.map((t) => {
                const passed = t.exit_code === 0 && !t.timed_out;
                return (
                  <div
                    key={t.id}
                    className={`rounded-lg border p-3.5 text-xs space-y-2 ${
                      passed
                        ? "border-emerald-200 bg-emerald-50/40"
                        : "border-rose-200 bg-rose-50/40"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 font-mono font-semibold text-slate-900">
                        {passed ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                        ) : (
                          <XCircle className="h-4 w-4 text-rose-600" />
                        )}
                        {t.command_identifier} ({t.target_type})
                      </span>
                      <div className="flex flex-wrap items-center gap-2 text-[11px]">
                        <span className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-slate-700">
                          {t.execution_environment}
                        </span>
                        {t.fault_injection_active && (
                          <span className="rounded border border-amber-300 bg-amber-100 px-2 py-0.5 font-semibold text-amber-900">
                            fault-injection
                          </span>
                        )}
                        <span className="font-mono text-slate-600">
                          exit={t.exit_code} • {t.passed_count ?? 0} passed / {t.failed_count ?? 0}{" "}
                          failed • {t.duration_ms} ms
                        </span>
                      </div>
                    </div>
                    <details open={!passed}>
                      <summary className="cursor-pointer text-[11px] font-medium text-slate-600 hover:text-slate-900">
                        {passed ? "View full pytest stdout" : "Failure output (auto-expanded)"}
                      </summary>
                      <pre className="mt-2 max-h-48 overflow-auto rounded-lg border border-slate-200 bg-slate-900 p-3 font-mono text-[11px] text-slate-100">
                        {t.stdout || t.stderr}
                      </pre>
                    </details>
                  </div>
                );
              })}
            </div>
          )}

          {inv.reviews.length > 0 && (
            <div className="space-y-2.5">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-600">
                <GitBranch className="h-3.5 w-3.5 text-indigo-600" />
                Human Engineering Review &amp; GitHub PR Gate
              </h4>
              {inv.reviews.map((rev) => (
                <div
                  key={rev.id}
                  className="rounded-lg border border-indigo-200 bg-indigo-50/50 p-3.5 text-xs space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 font-mono font-semibold text-indigo-900">
                      <GitCommitHorizontal className="h-3.5 w-3.5 text-indigo-600" />
                      {rev.git_branch} ({rev.commit_sha?.slice(0, 10)})
                    </span>
                    <span className="rounded border border-indigo-200 bg-white px-2 py-0.5 font-mono text-[11px] text-slate-800">
                      approval: {rev.approval_status} • {rev.integration_status}
                    </span>
                  </div>

                  {rev.decision_notes && <p className="text-slate-700">{rev.decision_notes}</p>}
                  {rev.failure_details && (
                    <p className="text-amber-800">{rev.failure_details}</p>
                  )}
                  {rev.pr_url && (
                    <a
                      href={rev.pr_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-semibold text-indigo-700 underline hover:text-indigo-900"
                    >
                      View Pull Request ({rev.pr_url}) <ExternalLink className="h-3 w-3" />
                    </a>
                  )}

                  {rev.approval_status === "pending" && (
                    <div className="flex flex-col gap-2 border-t border-indigo-200/70 pt-2.5 sm:flex-row sm:items-center">
                      <input
                        type="text"
                        value={reviewNotes}
                        onChange={(e) => setReviewNotes(e.target.value)}
                        placeholder="Optional human approval/rejection notes..."
                        className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={isDisabled}
                          onClick={() => void handleReviewDecision(rev.id, "approved")}
                          className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                        >
                          Approve &amp; Stage PR
                        </button>
                        <button
                          type="button"
                          disabled={isDisabled}
                          onClick={() => void handleReviewDecision(rev.id, "rejected")}
                          className="rounded-lg border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                        >
                          Reject &amp; Rollback
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {inv.escalations.length > 0 && (
            <div className="space-y-2">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-rose-700">
                <AlertOctagon className="h-3.5 w-3.5" />
                Escalation Package ({inv.escalations.length})
              </h4>
              {inv.escalations.map((esc) => (
                <div
                  key={esc.id}
                  className="rounded-lg border border-rose-200 bg-rose-50 p-3.5 text-xs space-y-1.5 text-rose-950"
                >
                  <p className="font-semibold text-rose-900">{esc.reason}</p>
                  <p>
                    <span className="font-semibold text-rose-800">Impact:</span> {esc.business_impact}
                  </p>
                  <p>
                    <span className="font-semibold text-rose-800">Reproduction:</span>{" "}
                    {esc.reproduction_steps}
                  </p>
                  <p>
                    <span className="font-semibold text-rose-800">Test Failure Summary:</span>{" "}
                    {esc.test_failure_summary}
                  </p>
                  <p>
                    <span className="font-semibold text-rose-800">Recommended Actions:</span>{" "}
                    {esc.recommended_actions}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
