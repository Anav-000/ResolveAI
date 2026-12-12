import { FormEvent, useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, ClipboardCheck, RefreshCw, ShieldAlert } from "lucide-react";
import {
  decidePRDVersion,
  fetchApprovalsGovernance,
  resolveRequirementConflict,
} from "../services/productApi";
import type { ApprovalGovernanceOverview, AuthUser } from "../types/api";

interface ApprovalsPageProps {
  currentUser: AuthUser;
  onOpenCase: (caseId: string) => void;
}

export function ApprovalsPage({ currentUser, onOpenCase }: ApprovalsPageProps) {
  const [data, setData] = useState<ApprovalGovernanceOverview | null>(null);
  const [comments, setComments] = useState<Record<string, string>>({});
  const [resolutions, setResolutions] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState<boolean>(true);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const canResolve = currentUser.permissions.includes("cases:resolve_conflict");
  const canApprove = currentUser.permissions.includes("cases:approve_prd");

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
          <h2 className="text-lg font-semibold text-slate-900">
            Stakeholder Approvals &amp; Conflict Governance
          </h2>
          <p className="text-xs text-slate-500">
            Side-by-side stakeholder contradiction comparison, approval blocking gates, and decision
            history.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700"
        >
          {error}
        </div>
      )}

      {loading || !data ? (
        <p className="text-xs text-slate-500">Loading governance queue...</p>
      ) : (
        <div className="space-y-6">
          {/* Unresolved Conflicts */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <ShieldAlert className="h-4 w-4 text-amber-600" />
              Unresolved Requirement Conflicts ({data.unresolved_conflicts.length})
            </h3>
            {data.unresolved_conflicts.length === 0 ? (
              <p className="text-xs text-slate-500">
                No unresolved conflicts — all stakeholder requirements are currently aligned.
              </p>
            ) : (
              <div className="space-y-3">
                {data.unresolved_conflicts.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-xl border border-rose-200 bg-rose-50/50 p-4 text-xs space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="rounded border border-rose-200 bg-white px-2 py-0.5 font-semibold uppercase text-rose-700">
                        {c.severity} conflict • PRD Approval Blocked
                      </span>
                      <button
                        type="button"
                        onClick={() => onOpenCase(c.case_id)}
                        className="inline-flex items-center gap-1 font-medium text-indigo-700 hover:underline"
                      >
                        Open Case <ArrowRight className="h-3 w-3" />
                      </button>
                    </div>

                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="rounded-lg border border-slate-200 bg-white p-3">
                        <p className="font-mono text-[11px] font-semibold text-indigo-700">
                          Stakeholder A: {c.stakeholder_a_identity}
                        </p>
                        <p className="mt-1 text-slate-800">{c.existing_statement}</p>
                      </div>
                      <div className="rounded-lg border border-amber-200 bg-white p-3">
                        <p className="font-mono text-[11px] font-semibold text-amber-800">
                          Stakeholder B: {c.stakeholder_b_identity}
                        </p>
                        <p className="mt-1 text-slate-800">{c.conflicting_statement}</p>
                      </div>
                    </div>

                    <div className="grid gap-2 text-[11px] text-slate-600 sm:grid-cols-2">
                      <p>
                        <span className="font-semibold text-slate-800">Explanation:</span>{" "}
                        {c.explanation}
                      </p>
                      <p>
                        <span className="font-semibold text-slate-800">Implications:</span>{" "}
                        {c.business_implications} / {c.technical_implications}
                      </p>
                    </div>

                    {c.resolution_options.length > 0 && (
                      <p className="text-[11px] text-slate-700">
                        <span className="font-semibold text-slate-900">Proposed Options:</span>{" "}
                        {c.resolution_options.join(" | ")}
                      </p>
                    )}

                    {canResolve ? (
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
                          className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
                        />
                        <button
                          type="submit"
                          disabled={busy || !(resolutions[c.id] ?? "").trim()}
                          className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-50"
                        >
                          Resolve Conflict
                        </button>
                      </form>
                    ) : (
                      <p className="text-[11px] font-medium text-slate-500">
                        Read-only role ({currentUser.role}) — authorised stakeholder/PM required to
                        resolve.
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* PRD Approval History & Pending Decisions */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <ClipboardCheck className="h-4 w-4 text-emerald-600" />
              PRD Approval Records ({data.approvals.length})
            </h3>
            {data.approvals.length === 0 ? (
              <p className="text-xs text-slate-500">No PRD approval records yet.</p>
            ) : (
              <div className="space-y-2.5">
                {data.approvals.map((a) => (
                  <div
                    key={a.id}
                    className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 text-xs space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-mono font-semibold text-slate-800">
                          PRD Version {a.prd_version_id.slice(0, 8)}
                        </span>{" "}
                        •{" "}
                        <span className="rounded border border-slate-200 bg-white px-2 py-0.5 uppercase font-semibold text-indigo-700">
                          {a.status}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => onOpenCase(a.case_id)}
                        className="inline-flex items-center gap-1 font-medium text-indigo-700 hover:underline"
                      >
                        Open Case <ArrowRight className="h-3 w-3" />
                      </button>
                    </div>
                    {a.approver_identity && (
                      <p className="text-slate-600">
                        Decided by{" "}
                        <span className="font-mono font-semibold text-slate-800">
                          {a.approver_identity}
                        </span>
                        : {a.decision_comments}
                      </p>
                    )}
                    {a.status === "pending" && canApprove && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        <input
                          type="text"
                          value={comments[a.id] ?? ""}
                          onChange={(e) =>
                            setComments((prev) => ({ ...prev, [a.id]: e.target.value }))
                          }
                          placeholder="Approval/review comment..."
                          className="min-w-[220px] flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
                        />
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            handleApprovalDecision(a.case_id, a.prd_version_id, a.id, "approved")
                          }
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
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
                          className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-50"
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
