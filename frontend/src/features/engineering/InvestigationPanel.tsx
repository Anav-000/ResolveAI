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
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-100">
            <FlaskConical className="h-4 w-4 text-indigo-400" />
            Engineering Investigation &amp; Sandbox Patching
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            Isolated per-case workspace • AST-validated patching • Real pytest execution
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleToggleFaultInjection()}
            disabled={isDisabled}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition ${
              ws?.fault_injection_enabled
                ? "border-amber-500/50 bg-amber-500/20 text-amber-200"
                : "border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700"
            }`}
            title="Evaluation-only controlled failure toggle for testing rollback and escalation"
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            {ws?.fault_injection_enabled
              ? "Eval Fault Injection: ON"
              : "Eval Fault Injection: OFF"}
          </button>

          <button
            type="button"
            onClick={() => void handleStartOrResume()}
            disabled={isDisabled}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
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
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="text-slate-400">Workspace ID:</span>{" "}
            <span className="font-mono text-slate-200">{ws.id.slice(0, 8)}</span>{" "}
            <span className="mx-2 text-slate-700">|</span>
            <span className="text-slate-400">Baseline Hash:</span>{" "}
            <span className="font-mono text-slate-300">{ws.baseline_hash.slice(0, 12)}</span>
            <span className="mx-2 text-slate-700">|</span>
            <span className="text-slate-400">Current Hash:</span>{" "}
            <span className="font-mono text-slate-300">{ws.current_hash.slice(0, 12)}</span>
          </div>
          {ws.fault_injection_enabled && (
            <span className="rounded bg-amber-500/20 px-2 py-0.5 text-[11px] font-semibold text-amber-300">
              EVALUATION_ONLY_FAULT_INJECTION ACTIVE
            </span>
          )}
        </div>
      )}

      {!inv ? (
        <p className="text-xs text-slate-400">
          No engineering investigation started yet. Click{" "}
          <span className="font-medium text-slate-200">Start Investigation</span> to create an
          isolated sandbox workspace and run autonomous reproduction, root-cause analysis, and
          regression testing.
        </p>
      ) : (
        <div className="space-y-4">
          {/* Expected vs Actual + AI Root Cause Hypothesis */}
          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-200">Expected vs. Actual</span>
                <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                  reproduction: {inv.reproduction_status}
                </span>
              </div>
              <p className="text-slate-300">
                <span className="text-slate-400">Expected:</span>{" "}
                {inv.expected_behaviour ?? "Pending"}
              </p>
              <p className="text-slate-300">
                <span className="text-slate-400">Actual:</span>{" "}
                {inv.actual_behaviour ?? "Pending"}
              </p>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-200">AI Hypothesis &amp; Status</span>
                <span className="rounded bg-indigo-500/15 px-2 py-0.5 font-mono text-[10px] text-indigo-300">
                  {inv.status}
                </span>
              </div>
              <p className="text-slate-300">
                {inv.root_cause_hypothesis ?? "Root cause hypothesis not recorded yet."}
              </p>
              {inv.investigation_summary && (
                <p className="text-slate-400">{inv.investigation_summary}</p>
              )}
            </div>
          </div>

          {/* Patch Attempts & Diffs */}
          {inv.patch_attempts.length > 0 && (
            <div className="space-y-2">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Patch Attempts ({inv.patch_attempts.length})
              </h4>
              {inv.patch_attempts.map((patch) => (
                <div
                  key={patch.id}
                  className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">
                      Attempt #{patch.attempt_number} — {patch.affected_files.join(", ")}
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                        validation: {patch.validation_status}
                      </span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                        app: {patch.application_status}
                      </span>
                      {patch.rollback_status !== "not_needed" && (
                        <span className="inline-flex items-center gap-1 rounded bg-amber-500/15 px-2 py-0.5 font-mono text-[10px] text-amber-300">
                          <RotateCcw className="h-3 w-3" />
                          {patch.rollback_status}
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="text-slate-300">{patch.rationale}</p>
                  <pre className="max-h-48 overflow-auto rounded border border-slate-800 bg-slate-900 p-2 font-mono text-[11px] text-emerald-200/90">
                    {patch.proposed_diff}
                  </pre>
                </div>
              ))}
            </div>
          )}

          {/* Real Test Executions */}
          {inv.test_executions.length > 0 && (
            <div className="space-y-2">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                <Terminal className="h-3.5 w-3.5 text-indigo-400" />
                Real Test Executions ({inv.test_executions.length})
              </h4>
              {inv.test_executions.map((t) => {
                const passed = t.exit_code === 0 && !t.timed_out;
                return (
                  <div
                    key={t.id}
                    className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 font-mono font-semibold text-slate-200">
                        {passed ? (
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                        ) : (
                          <XCircle className="h-3.5 w-3.5 text-rose-400" />
                        )}
                        {t.command_identifier} ({t.target_type})
                      </span>
                      <div className="flex flex-wrap items-center gap-2 text-[11px]">
                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-slate-300">
                          {t.execution_environment}
                        </span>
                        {t.fault_injection_active && (
                          <span className="rounded bg-amber-500/20 px-2 py-0.5 text-amber-300">
                            fault-injection
                          </span>
                        )}
                        <span className="text-slate-400">
                          exit={t.exit_code} • {t.passed_count ?? 0} passed / {t.failed_count ?? 0}{" "}
                          failed • {t.duration_ms} ms
                        </span>
                      </div>
                    </div>
                    <pre className="max-h-40 overflow-auto rounded border border-slate-800 bg-slate-900 p-2 font-mono text-[11px] text-slate-300">
                      {t.stdout || t.stderr}
                    </pre>
                  </div>
                );
              })}
            </div>
          )}

          {/* Engineering Reviews & Git / PR Controls */}
          {inv.reviews.length > 0 && (
            <div className="space-y-2">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                <GitBranch className="h-3.5 w-3.5 text-indigo-400" />
                Human Engineering Review &amp; Git/PR Gate
              </h4>
              {inv.reviews.map((rev) => (
                <div
                  key={rev.id}
                  className="rounded-lg border border-indigo-500/30 bg-indigo-500/5 p-3 text-xs space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 font-mono text-indigo-200">
                      <GitCommitHorizontal className="h-3.5 w-3.5" />
                      {rev.git_branch} ({rev.commit_sha?.slice(0, 10)})
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200">
                      approval: {rev.approval_status} • {rev.integration_status}
                    </span>
                  </div>

                  {rev.decision_notes && <p className="text-slate-300">{rev.decision_notes}</p>}
                  {rev.failure_details && (
                    <p className="text-amber-300">{rev.failure_details}</p>
                  )}
                  {rev.pr_url && (
                    <a
                      href={rev.pr_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-indigo-300 underline"
                    >
                      View Pull Request <ExternalLink className="h-3 w-3" />
                    </a>
                  )}

                  {rev.approval_status === "pending" && (
                    <div className="flex flex-col gap-2 border-t border-slate-800 pt-2 sm:flex-row sm:items-center">
                      <input
                        type="text"
                        value={reviewNotes}
                        onChange={(e) => setReviewNotes(e.target.value)}
                        placeholder="Optional human approval/rejection notes..."
                        className="flex-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={isDisabled}
                          onClick={() => void handleReviewDecision(rev.id, "approved")}
                          className="rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                        >
                          Approve &amp; Stage PR
                        </button>
                        <button
                          type="button"
                          disabled={isDisabled}
                          onClick={() => void handleReviewDecision(rev.id, "rejected")}
                          className="rounded border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-500/25 disabled:opacity-50"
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

          {/* Escalations */}
          {inv.escalations.length > 0 && (
            <div className="space-y-2">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-rose-300">
                <AlertOctagon className="h-3.5 w-3.5" />
                Escalation Package ({inv.escalations.length})
              </h4>
              {inv.escalations.map((esc) => (
                <div
                  key={esc.id}
                  className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs space-y-1.5 text-rose-100"
                >
                  <p className="font-semibold">{esc.reason}</p>
                  <p>
                    <span className="text-rose-300">Impact:</span> {esc.business_impact}
                  </p>
                  <p>
                    <span className="text-rose-300">Reproduction:</span> {esc.reproduction_steps}
                  </p>
                  <p>
                    <span className="text-rose-300">Test Failure Summary:</span>{" "}
                    {esc.test_failure_summary}
                  </p>
                  <p>
                    <span className="text-rose-300">Recommended Actions:</span>{" "}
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
