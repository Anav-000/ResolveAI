import { FormEvent, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  GitBranch,
  Play,
  ShieldAlert,
  Ticket,
  Users,
} from "lucide-react";
import {
  decidePRDVersion,
  generateTicketsForPRD,
  resolveRequirementConflict,
  startProductPlanning,
} from "../../services/productApi";
import type { CaseDetailData } from "../../types/api";

interface ProductManagementPanelProps {
  detail: CaseDetailData;
  busy: boolean;
  onRefresh: () => Promise<void>;
  onError: (code: string, message: string) => void;
}

function approvalBadgeClass(status: string): string {
  switch (status) {
    case "approved":
      return "bg-emerald-500/20 text-emerald-300 border-emerald-500/40";
    case "awaiting_approval":
      return "bg-amber-500/20 text-amber-300 border-amber-500/40";
    case "changes_requested":
    case "rejected":
      return "bg-rose-500/20 text-rose-300 border-rose-500/40";
    case "superseded":
      return "bg-slate-700/60 text-slate-400 border-slate-700";
    default:
      return "bg-sky-500/15 text-sky-300 border-sky-500/30";
  }
}

export function ProductManagementPanel({
  detail,
  busy,
  onRefresh,
  onError,
}: ProductManagementPanelProps) {
  const req = detail.product_requirement;
  const caseData = detail.case;

  const isProductCase =
    req !== null ||
    caseData.current_classification === "new_feature" ||
    caseData.current_classification === "enhancement" ||
    [
      "ready_for_product_planning",
      "product_discovery",
      "prd_drafted",
      "requirement_conflict",
      "awaiting_stakeholder_approval",
      "prd_approved",
      "tickets_created",
      "changes_requested",
    ].includes(caseData.status);

  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(null);
  const [approvalComments, setApprovalComments] = useState<string>("");
  const [conflictResolutionText, setConflictResolutionText] = useState<Record<string, string>>({});
  const [localBusy, setLocalBusy] = useState<boolean>(false);

  const activePRD = useMemo(() => {
    if (!req || req.prd_versions.length === 0) return null;
    if (selectedVersionId) {
      const found = req.prd_versions.find((v) => v.id === selectedVersionId);
      if (found) return found;
    }
    return req.prd_versions[0];
  }, [req, selectedVersionId]);

  if (!isProductCase) {
    return null;
  }

  const isWorking = busy || localBusy;
  const unresolvedConflicts = (req?.conflicts ?? []).filter(
    (c) => c.resolution_status === "unresolved"
  );
  const hasMaterialBlocking =
    unresolvedConflicts.some((c) => c.severity === "material") ||
    Boolean(activePRD?.has_unresolved_material_gaps);
  const isCurrentVersion = Boolean(
    req && activePRD && activePRD.id === req.current_version_id
  );

  async function handleStartOrResumeProduct() {
    setLocalBusy(true);
    try {
      await startProductPlanning(caseData.id);
      await onRefresh();
    } catch (err) {
      onError(
        (err as { code?: string }).code ?? "PRODUCT_PLANNING_FAILED",
        err instanceof Error ? err.message : "Failed to run product discovery/planning"
      );
    } finally {
      setLocalBusy(false);
    }
  }

  async function handleDecision(decision: "approved" | "changes_requested" | "rejected") {
    if (!req || !activePRD) return;
    if (!approvalComments.trim()) {
      onError("COMMENTS_REQUIRED", "Please enter decision comments before submitting approval.");
      return;
    }
    setLocalBusy(true);
    try {
      await decidePRDVersion(caseData.id, activePRD.id, {
        decision,
        comments: approvalComments.trim(),
        expected_requirement_version: req.version,
      });
      setApprovalComments("");
      await onRefresh();
    } catch (err) {
      onError(
        (err as { code?: string }).code ?? "PRD_APPROVAL_FAILED",
        err instanceof Error ? err.message : "Approval action failed"
      );
    } finally {
      setLocalBusy(false);
    }
  }

  async function handleResolveConflict(e: FormEvent, conflictId: string) {
    e.preventDefault();
    const resolution = (conflictResolutionText[conflictId] ?? "").trim();
    if (!resolution) return;
    setLocalBusy(true);
    try {
      await resolveRequirementConflict(caseData.id, conflictId, {
        approved_resolution: resolution,
        supersede_existing_decision: true,
      });
      await onRefresh();
    } catch (err) {
      onError(
        (err as { code?: string }).code ?? "CONFLICT_RESOLUTION_FAILED",
        err instanceof Error ? err.message : "Failed to resolve conflict"
      );
    } finally {
      setLocalBusy(false);
    }
  }

  async function handleGenerateTickets() {
    if (!activePRD) return;
    setLocalBusy(true);
    try {
      await generateTicketsForPRD(caseData.id, activePRD.id);
      await onRefresh();
    } catch (err) {
      onError(
        (err as { code?: string }).code ?? "TICKET_GENERATION_FAILED",
        err instanceof Error ? err.message : "Failed to generate engineering tickets"
      );
    } finally {
      setLocalBusy(false);
    }
  }

  return (
    <section
      aria-label="Product Management & PRD"
      className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-4"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <FileText className="h-4 w-4 text-sky-400" />
            Product Management, Versioned PRD & Stakeholder Governance
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            {req
              ? `Requirement status: ${req.status} • Current PRD: v${req.current_version_number} • Req concurrency v${req.version}`
              : "Ready for autonomous product discovery, alternative evaluation, and structured PRD drafting."}
          </p>
        </div>
        <button
          type="button"
          disabled={isWorking}
          onClick={handleStartOrResumeProduct}
          className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {req ? "Continue PM Agent" : "Start Product Discovery"}
        </button>
      </div>

      {/* Stakeholders & Decisions */}
      {req && (
        <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                <Users className="h-3.5 w-3.5 text-sky-400" />
                Stakeholder Decisions ({req.decisions.length})
              </span>
              <span className="text-[11px] text-slate-400">
                {req.stakeholder_identities.length} contributor(s)
              </span>
            </div>
            {req.decisions.length === 0 ? (
              <p className="text-xs text-slate-500">No agreed decisions recorded yet.</p>
            ) : (
              <ul className="space-y-1.5 max-h-44 overflow-y-auto pr-1 text-xs">
                {req.decisions.map((d) => (
                  <li
                    key={d.id}
                    className={`rounded border p-2 ${
                      d.status === "superseded"
                        ? "border-slate-800 bg-slate-900/40 text-slate-500 line-through"
                        : "border-slate-800 bg-slate-900/80 text-slate-200"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 text-[10px]">
                      <span className="font-mono text-sky-300">{d.stakeholder_identity}</span>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 uppercase text-slate-300">
                        {d.status} • {d.category}
                      </span>
                    </div>
                    <p className="mt-1">{d.statement}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Requirement Conflicts */}
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
                Requirement Conflicts ({req.conflicts.length})
              </span>
              {unresolvedConflicts.length > 0 && (
                <span className="rounded bg-rose-500/20 px-2 py-0.5 text-[10px] font-semibold text-rose-300">
                  {unresolvedConflicts.length} UNRESOLVED (APPROVAL BLOCKED)
                </span>
              )}
            </div>
            {req.conflicts.length === 0 ? (
              <p className="text-xs text-slate-500">No conflicting stakeholder statements detected.</p>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto pr-1 text-xs">
                {req.conflicts.map((c) => (
                  <div
                    key={c.id}
                    className={`rounded-lg border p-2.5 space-y-1.5 ${
                      c.resolution_status === "unresolved"
                        ? "border-rose-500/40 bg-rose-950/20"
                        : "border-emerald-500/30 bg-emerald-950/10"
                    }`}
                  >
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="font-semibold uppercase text-rose-300">
                        {c.severity} conflict • {c.resolution_status}
                      </span>
                    </div>
                    <p className="text-slate-300">
                      <span className="font-mono text-sky-300">{c.stakeholder_a_identity}</span>:{" "}
                      &ldquo;{c.existing_statement}&rdquo;
                    </p>
                    <p className="text-slate-300">
                      <span className="font-mono text-amber-300">{c.stakeholder_b_identity}</span>:{" "}
                      &ldquo;{c.conflicting_statement}&rdquo;
                    </p>
                    <p className="text-[11px] text-slate-400">{c.explanation}</p>
                    {c.resolution_options.length > 0 && (
                      <div className="text-[11px] text-slate-400">
                        <span className="font-medium text-slate-300">Options:</span>{" "}
                        {c.resolution_options.join(" | ")}
                      </div>
                    )}
                    {c.resolution_status === "resolved" ? (
                      <p className="rounded bg-emerald-500/15 px-2 py-1 text-[11px] text-emerald-300">
                        Resolved by {c.resolution_author_identity}: {c.approved_resolution}
                      </p>
                    ) : (
                      <form
                        onSubmit={(e) => handleResolveConflict(e, c.id)}
                        className="mt-1.5 flex gap-1.5"
                      >
                        <input
                          type="text"
                          value={conflictResolutionText[c.id] ?? ""}
                          onChange={(e) =>
                            setConflictResolutionText((prev) => ({
                              ...prev,
                              [c.id]: e.target.value,
                            }))
                          }
                          placeholder="Enter authorised human resolution..."
                          className="flex-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100"
                        />
                        <button
                          type="submit"
                          disabled={isWorking || !(conflictResolutionText[c.id] ?? "").trim()}
                          className="rounded bg-amber-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-amber-500 disabled:opacity-50"
                        >
                          Resolve
                        </button>
                      </form>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Versioned PRD Viewer & Approval Gate */}
      {req && activePRD && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div className="flex flex-wrap items-center gap-2">
              <GitBranch className="h-4 w-4 text-sky-400" />
              <span className="text-sm font-semibold text-slate-100">
                PRD v{activePRD.version_number}
              </span>
              <span
                className={`rounded border px-2 py-0.5 text-[11px] font-medium ${approvalBadgeClass(
                  activePRD.approval_status
                )}`}
              >
                {activePRD.approval_status}
              </span>
              {activePRD.approval_status !== "approved" && (
                <span className="text-[11px] text-amber-300">
                  (Draft / Pre-Approval Content)
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {req.prd_versions.map((pv) => (
                <button
                  key={pv.id}
                  type="button"
                  onClick={() => setSelectedVersionId(pv.id)}
                  className={`rounded px-2 py-1 text-xs font-mono ${
                    pv.id === activePRD.id
                      ? "bg-sky-600 text-white"
                      : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                  }`}
                >
                  v{pv.version_number} ({pv.approval_status})
                </button>
              ))}
            </div>
          </div>

          <p className="text-xs text-slate-400">
            <span className="font-medium text-slate-300">Change summary:</span>{" "}
            {activePRD.change_summary} • Author: {activePRD.author_identity}
          </p>

          <div className="grid gap-3 md:grid-cols-2 text-xs">
            <div className="space-y-2 rounded border border-slate-800 bg-slate-900/50 p-3">
              <h4 className="font-semibold text-slate-200">Business Problem & Workflow</h4>
              <p className="text-slate-300">{activePRD.content.business_problem}</p>
              <p className="text-slate-400">
                <span className="font-medium text-slate-300">Affected users:</span>{" "}
                {activePRD.content.affected_users.join(", ")}
              </p>
              <p className="text-slate-400">
                <span className="font-medium text-slate-300">Current workflow:</span>{" "}
                {activePRD.content.current_workflow}
              </p>
            </div>

            <div className="space-y-2 rounded border border-slate-800 bg-slate-900/50 p-3">
              <h4 className="font-semibold text-slate-200">
                Proposed Solution & Alternatives ({activePRD.content.alternative_solutions.length})
              </h4>
              <p className="text-slate-300">{activePRD.content.proposed_solution}</p>
              <ul className="space-y-1 text-[11px] text-slate-400">
                {activePRD.content.alternative_solutions.map((alt, i) => (
                  <li key={i}>
                    <span className="font-semibold text-slate-200">
                      {alt.recommended ? "★ " : "• "}
                      {alt.option}
                    </span>{" "}
                    — Pros: {alt.pros.join("; ")} | Cons: {alt.cons.join("; ")}
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-2 rounded border border-slate-800 bg-slate-900/50 p-3">
              <h4 className="font-semibold text-slate-200">
                Testable Acceptance Criteria ({activePRD.content.acceptance_criteria.length})
              </h4>
              <ul className="space-y-1 text-slate-300">
                {activePRD.content.acceptance_criteria.map((ac) => (
                  <li key={ac.id}>
                    <span className="font-mono text-sky-300">{ac.id}:</span> {ac.criterion}{" "}
                    <span className="text-slate-500">({ac.verification_method})</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-2 rounded border border-slate-800 bg-slate-900/50 p-3">
              <h4 className="font-semibold text-slate-200">
                Baseline vs Success Metrics
              </h4>
              <div className="space-y-1">
                {activePRD.content.baseline_metrics.map((m, i) => (
                  <div key={`b-${i}`} className="flex items-center justify-between gap-2 text-slate-400">
                    <span>Baseline — {m.name}: {m.value_or_target}</span>
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px]">{m.source_type}</span>
                  </div>
                ))}
                {activePRD.content.success_metrics.map((m, i) => (
                  <div key={`s-${i}`} className="flex items-center justify-between gap-2 text-emerald-300">
                    <span>Target — {m.name}: {m.value_or_target}</span>
                    <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px]">{m.source_type}</span>
                  </div>
                ))}
              </div>
              {activePRD.content.open_questions.length > 0 && (
                <div className="pt-2 border-t border-slate-800">
                  <span className="font-semibold text-amber-300">Open Questions:</span>
                  <ul className="list-disc pl-4 text-amber-200/80">
                    {activePRD.content.open_questions.map((q, i) => (
                      <li key={i}>{q}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </div>

          {/* Human Approval Gate */}
          {isCurrentVersion && (
            <div className="rounded-lg border border-slate-800 bg-slate-900/80 p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                  <ClipboardCheck className="h-3.5 w-3.5 text-emerald-400" />
                  Stakeholder Approval Gate (PRD v{activePRD.version_number})
                </span>
                {hasMaterialBlocking && (
                  <span className="inline-flex items-center gap-1 text-[11px] text-rose-300">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Final approval blocked until conflicts & material gaps are resolved
                  </span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  value={approvalComments}
                  onChange={(e) => setApprovalComments(e.target.value)}
                  placeholder="Enter stakeholder approval/review comment..."
                  className="min-w-[240px] flex-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                />
                <button
                  type="button"
                  disabled={isWorking || hasMaterialBlocking || activePRD.approval_status === "approved"}
                  onClick={() => handleDecision("approved")}
                  className="inline-flex items-center gap-1 rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-40"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Approve PRD
                </button>
                <button
                  type="button"
                  disabled={isWorking}
                  onClick={() => handleDecision("changes_requested")}
                  className="rounded bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500 disabled:opacity-40"
                >
                  Request Changes
                </button>
                <button
                  type="button"
                  disabled={isWorking}
                  onClick={() => handleDecision("rejected")}
                  className="rounded bg-rose-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-600 disabled:opacity-40"
                >
                  Reject
                </button>
              </div>
            </div>
          )}

          {/* Tickets Panel */}
          <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                <Ticket className="h-3.5 w-3.5 text-indigo-400" />
                Actionable Engineering Tickets ({req.tickets.length})
              </span>
              {activePRD.approval_status === "approved" && req.tickets.length === 0 && (
                <button
                  type="button"
                  disabled={isWorking}
                  onClick={handleGenerateTickets}
                  className="rounded bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
                >
                  Generate Tickets from Approved PRD
                </button>
              )}
            </div>
            {req.tickets.length === 0 ? (
              <p className="text-xs text-slate-500">
                {activePRD.approval_status === "approved"
                  ? "PRD is approved. Generate engineering tickets when ready."
                  : "Engineering ticket generation is locked until a PRD version receives human approval."}
              </p>
            ) : (
              <div className="grid gap-2 md:grid-cols-2">
                {req.tickets.map((t) => (
                  <div
                    key={t.id}
                    className="rounded border border-slate-800 bg-slate-950/70 p-2.5 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-indigo-300">
                        {t.ticket_key}
                      </span>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase text-slate-300">
                        {t.priority} • {t.status}
                      </span>
                    </div>
                    <p className="font-medium text-slate-100">{t.title}</p>
                    <p className="text-[11px] text-slate-400">{t.scope}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
