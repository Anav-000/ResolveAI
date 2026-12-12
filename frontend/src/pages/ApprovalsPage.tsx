import { FormEvent, useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, ClipboardCheck, RefreshCw, ShieldAlert } from "lucide-react";
import {
  decidePRDVersion,
  fetchApprovalsGovernance,
  resolveRequirementConflict,
} from "../services/productApi";
import type { ApprovalGovernanceOverview } from "../types/api";

interface ApprovalsPageProps {
  onOpenCase: (caseId: string) => void;
}

export function ApprovalsPage({ onOpenCase }: ApprovalsPageProps) {
  const [data, setData] = useState<ApprovalGovernanceOverview | null>(null);
  const [comments, setComments] = useState<Record<string, string>>({});
  const [resolutions, setResolutions] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState<boolean>(true);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      setData(await fetchApprovalsGovernance());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load approvals");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function handleApprovalDecision(
    caseId: string,
    prdVersionId: string,
    approvalId: string,
    decision: "approved" | "changes_requested" | "rejected"
  ) {
    const comment = (comments[approvalId] ?? "").trim();
    if (!comment) {
      setError("Decision comments are required.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await decidePRDVersion(caseId, prdVersionId, { decision, comments: comment });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval decision failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleConflictResolve(e: FormEvent, caseId: string, conflictId: string) {
    e.preventDefault();
    const text = (resolutions[conflictId] ?? "").trim();
    if (!text) return;
    setBusy(true);
    setError(null);
    try {
      await resolveRequirementConflict(caseId, conflictId, { approved_resolution: text });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Conflict resolution failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">
            Stakeholder Approvals & Conflict Governance
          </h2>
          <p className="text-xs text-slate-400">
            Explicit version-bound PRD approvals and unresolved stakeholder conflict resolution.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      {loading || !data ? (
        <p className="text-xs text-slate-400">Loading governance queue...</p>
      ) : (
        <div className="space-y-5">
          {/* Unresolved Conflicts */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <ShieldAlert className="h-4 w-4 text-amber-400" />
              Unresolved Requirement Conflicts ({data.unresolved_conflicts.length})
            </h3>
            {data.unresolved_conflicts.length === 0 ? (
              <p className="text-xs text-slate-500">No unresolved conflicts.</p>
            ) : (
              <div className="space-y-3">
                {data.unresolved_conflicts.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-lg border border-rose-500/40 bg-rose-950/20 p-3 text-xs space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-rose-300 uppercase">
                        {c.severity} conflict
                      </span>
                      <button
                        type="button"
                        onClick={() => onOpenCase(c.case_id)}
                        className="inline-flex items-center gap-1 text-sky-300 hover:underline"
                      >
                        Open Case <ArrowRight className="h-3 w-3" />
                      </button>
                    </div>
                    <p className="text-slate-200">
                      <span className="font-mono text-sky-300">{c.stakeholder_a_identity}</span>:{" "}
                      {c.existing_statement}
                    </p>
                    <p className="text-slate-200">
                      <span className="font-mono text-amber-300">{c.stakeholder_b_identity}</span>:{" "}
                      {c.conflicting_statement}
                    </p>
                    <p className="text-slate-400">{c.explanation}</p>
                    <form
                      onSubmit={(e) => handleConflictResolve(e, c.case_id, c.id)}
                      className="flex gap-2"
                    >
                      <input
                        type="text"
                        value={resolutions[c.id] ?? ""}
                        onChange={(e) =>
                          setResolutions((prev) => ({ ...prev, [c.id]: e.target.value }))
                        }
                        placeholder="Approved resolution statement..."
                        className="flex-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                      />
                      <button
                        type="submit"
                        disabled={busy || !(resolutions[c.id] ?? "").trim()}
                        className="rounded bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500 disabled:opacity-50"
                      >
                        Resolve Conflict
                      </button>
                    </form>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* PRD Approval History & Pending Decisions */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <ClipboardCheck className="h-4 w-4 text-emerald-400" />
              PRD Approval Records ({data.approvals.length})
            </h3>
            {data.approvals.length === 0 ? (
              <p className="text-xs text-slate-500">No PRD approval records yet.</p>
            ) : (
              <div className="space-y-2.5">
                {data.approvals.map((a) => (
                  <div
                    key={a.id}
                    className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-mono text-slate-300">
                          PRD Version {a.prd_version_id.slice(0, 8)}
                        </span>{" "}
                        • <span className="uppercase font-semibold text-sky-300">{a.status}</span>
                      </div>
                      <button
                        type="button"
                        onClick={() => onOpenCase(a.case_id)}
                        className="inline-flex items-center gap-1 text-indigo-300 hover:underline"
                      >
                        Open Case <ArrowRight className="h-3 w-3" />
                      </button>
                    </div>
                    {a.approver_identity && (
                      <p className="text-slate-400">
                        Decided by <span className="font-mono text-slate-200">{a.approver_identity}</span>:{" "}
                        {a.decision_comments}
                      </p>
                    )}
                    {a.status === "pending" && (
                      <div className="flex flex-wrap gap-2">
                        <input
                          type="text"
                          value={comments[a.id] ?? ""}
                          onChange={(e) =>
                            setComments((prev) => ({ ...prev, [a.id]: e.target.value }))
                          }
                          placeholder="Approval/review comment..."
                          className="min-w-[220px] flex-1 rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-100"
                        />
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            handleApprovalDecision(a.case_id, a.prd_version_id, a.id, "approved")
                          }
                          className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Approve
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            handleApprovalDecision(
                              a.case_id,
                              a.prd_version_id,
                              a.id,
                              "changes_requested"
                            )
                          }
                          className="rounded bg-amber-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-amber-500 disabled:opacity-50"
                        >
                          Request Changes
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
