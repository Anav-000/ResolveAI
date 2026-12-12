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
      return "bg-emerald-50 text-emerald-700 border-emerald-200";
    case "awaiting_approval":
      return "bg-amber-50 text-amber-800 border-amber-200";
    case "changes_requested":
    case "rejected":
      return "bg-rose-50 text-rose-700 border-rose-200";
    case "superseded":
      return "bg-slate-100 text-slate-600 border-slate-200";
    default:
      return "bg-indigo-50 text-indigo-700 border-indigo-200";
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
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div>
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <FileText className="h-4 w-4 text-indigo-600" />
            Product Management, Versioned PRD &amp; Stakeholder Governance
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            {req
              ? `Requirement status: ${req.status} • Current PRD: v${req.current_version_number} • Concurrency v${req.version}`
              : "Ready for autonomous product discovery, alternative evaluation, and structured PRD drafting."}
          </p>
        </div>
        <button
          type="button"
          disabled={isWorking}
          onClick={handleStartOrResumeProduct}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {req ? "Continue PM Agent" : "Start Product Discovery"}
        </button>
      </div>

      {req && (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-lg border border-slate-200 bg-slate-50/60 p-3.5 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                <Users className="h-3.5 w-3.5 text-indigo-600" />
                Stakeholder Decisions ({req.decisions.length})
              </span>
              <span className="text-[11px] text-slate-500">
                {req.stakeholder_identities.length} contributor(s)
              </span>
            </div>
            {req.decisions.length === 0 ? (
              <p className="text-xs text-slate-500">No agreed decisions recorded yet.</p>
            ) : (
              <ul className="space-y-1.5 max-h-48 overflow-y-auto pr-1 text-xs">
                {req.decisions.map((d) => (
                  <li
                    key={d.id}
                    className={`rounded-lg border p-2.5 ${
                      d.status === "superseded"
                        ? "border-slate-200 bg-slate-100/70 text-slate-500 line-through"
                        : "border-slate-200 bg-white text-slate-800"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 text-[10px]">
                      <span className="font-mono font-semibold text-indigo-700">
                        {d.stakeholder_identity}
                      </span>
                      <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 uppercase text-slate-600">
                        {d.status} • {d.category}
                      </span>
                    </div>
                    <p className="mt-1">{d.statement}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-lg border border-slate-200 bg-slate-50/60 p-3.5 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
                Requirement Conflicts ({req.conflicts.length})
              </span>
              {unresolvedConflicts.length > 0 && (
                <span className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-700">
                  {unresolvedConflicts.length} UNRESOLVED (APPROVAL BLOCKED)
                </span>
              )}
            </div>
            {req.conflicts.length === 0 ? (
              <p className="text-xs text-slate-500">No conflicting stakeholder statements detected.</p>
            ) : (
              <div className="space-y-2 max-h-72 overflow-y-auto pr-1 text-xs">
                {req.conflicts.map((c) => (
                  <div
                    key={c.id}
                    className={`rounded-lg border p-3 space-y-2 ${
                      c.resolution_status === "unresolved"
                        ? "border-rose-200 bg-rose-50/60"
                        : "border-emerald-200 bg-emerald-50/40"
                    }`}
                  >
                    <div className="flex items-center justify-between text-[10px]">
                      <span
                        className={`font-semibold uppercase ${
                          c.resolution_status === "unresolved" ? "text-rose-700" : "text-emerald-700"
                        }`}
                      >
                        {c.severity} conflict • {c.resolution_status}
                      </span>
                    </div>

                    <div className="grid gap-2 sm:grid-cols-2">
                      <div className="rounded border border-slate-200 bg-white p-2">
                        <p className="font-mono text-[10px] font-semibold text-indigo-700">
                          {c.stakeholder_a_identity}
                        </p>
                        <p className="mt-0.5 text-slate-700">&ldquo;{c.existing_statement}&rdquo;</p>
                      </div>
                      <div className="rounded border border-amber-200 bg-white p-2">
                        <p className="font-mono text-[10px] font-semibold text-amber-800">
                          {c.stakeholder_b_identity}
                        </p>
                        <p className="mt-0.5 text-slate-700">
                          &ldquo;{c.conflicting_statement}&rdquo;
                        </p>
                      </div>
                    </div>

                    <p className="text-[11px] text-slate-600">{c.explanation}</p>
                    {c.resolution_options.length > 0 && (
                      <div className="text-[11px] text-slate-600">
                        <span className="font-semibold text-slate-700">Options:</span>{" "}
                        {c.resolution_options.join(" | ")}
                      </div>
                    )}
                    {c.resolution_status === "resolved" ? (
                      <p className="rounded border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800">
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
                          className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-900"
                        />
                        <button
                          type="submit"
                          disabled={isWorking || !(conflictResolutionText[c.id] ?? "").trim()}
                          className="rounded-lg bg-amber-600 px-3 py-1 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-50"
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

      {req && activePRD && (
        <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
            <div className="flex flex-wrap items-center gap-2">
              <GitBranch className="h-4 w-4 text-indigo-600" />
              <span className="text-sm font-semibold text-slate-900">
                PRD v{activePRD.version_number}
              </span>
              <span
                className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${approvalBadgeClass(
                  activePRD.approval_status
                )}`}
              >
                {activePRD.approval_status}
              </span>
              {activePRD.approval_status !== "approved" && (
                <span className="text-[11px] font-medium text-amber-700">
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
                  className={`rounded-lg px-2.5 py-1 text-xs font-mono transition ${
                    pv.id === activePRD.id
                      ? "bg-indigo-600 text-white"
                      : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  v{pv.version_number} ({pv.approval_status})
                </button>
              ))}
            </div>
          </div>

          <p className="text-xs text-slate-600">
            <span className="font-semibold text-slate-800">Change summary:</span>{" "}
            {activePRD.change_summary} • Author:{" "}
            <span className="font-mono">{activePRD.author_identity}</span>
          </p>

          <div className="grid gap-3 md:grid-cols-2 text-xs">
            <div className="space-y-1.5 rounded-lg border border-slate-200 bg-white p-3.5">
              <h4 className="font-semibold text-slate-900">Business Problem &amp; Users</h4>
              <p className="text-slate-700">{activePRD.content.business_problem}</p>
              <p className="text-slate-600">
                <span className="font-semibold text-slate-800">Affected users:</span>{" "}
                {activePRD.content.affected_users.join(", ")}
              </p>
              <p className="text-slate-600">
                <span className="font-semibold text-slate-800">Current workflow:</span>{" "}
                {activePRD.content.current_workflow}
              </p>
              <p className="text-slate-600">
                <span className="font-semibold text-slate-800">Business impact:</span>{" "}
                {activePRD.content.business_impact}
              </p>
            </div>

            <div className="space-y-1.5 rounded-lg border border-slate-200 bg-white p-3.5">
              <h4 className="font-semibold text-slate-900">
                Proposed Solution &amp; Alternatives ({activePRD.content.alternative_solutions.length})
              </h4>
              <p className="text-slate-700">{activePRD.content.proposed_solution}</p>
              <ul className="space-y-1 text-[11px] text-slate-600">
                {activePRD.content.alternative_solutions.map((alt, i) => (
                  <li key={i}>
                    <span className="font-semibold text-slate-800">
                      {alt.recommended ? "★ " : "• "}
                      {alt.option}
                    </span>{" "}
                    — Pros: {alt.pros.join("; ")} | Cons: {alt.cons.join("; ")}
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-1.5 rounded-lg border border-slate-200 bg-white p-3.5">
              <h4 className="font-semibold text-slate-900">
                Goals, Non-Goals &amp; Requirements
              </h4>
              <p className="text-slate-600">
                <span className="font-semibold text-slate-800">Goals:</span>{" "}
                {activePRD.content.goals.join(" • ")}
              </p>
              <p className="text-slate-600">
                <span className="font-semibold text-slate-800">Non-Goals:</span>{" "}
                {activePRD.content.non_goals.join(" • ")}
              </p>
              <ul className="list-disc pl-4 text-slate-700">
                {activePRD.content.functional_requirements.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>

            <div className="space-y-1.5 rounded-lg border border-slate-200 bg-white p-3.5">
              <h4 className="font-semibold text-slate-900">
                Acceptance Criteria ({activePRD.content.acceptance_criteria.length}) &amp; Metrics
              </h4>
              <ul className="space-y-1 text-slate-700">
                {activePRD.content.acceptance_criteria.map((ac) => (
                  <li key={ac.id}>
                    <span className="font-mono font-semibold text-indigo-700">{ac.id}:</span>{" "}
                    {ac.criterion}{" "}
                    <span className="text-slate-500">({ac.verification_method})</span>
                  </li>
                ))}
              </ul>
              <div className="border-t border-slate-100 pt-2 space-y-1">
                {activePRD.content.baseline_metrics.map((m, i) => (
                  <div key={`b-${i}`} className="flex items-center justify-between gap-2 text-slate-600">
                    <span>
                      Baseline — {m.name}: {m.value_or_target}
                    </span>
                    <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px]">
                      {m.source_type}
                    </span>
                  </div>
                ))}
                {activePRD.content.success_metrics.map((m, i) => (
                  <div key={`s-${i}`} className="flex items-center justify-between gap-2 text-emerald-700">
                    <span>
                      Target — {m.name}: {m.value_or_target}
                    </span>
                    <span className="rounded border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 text-[10px]">
                      {m.source_type}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="space-y-1.5 rounded-lg border border-slate-200 bg-white p-3.5 md:col-span-2">
              <h4 className="font-semibold text-slate-900">
                Dependencies, Edge Cases, Risks &amp; Open Questions
              </h4>
              <div className="grid gap-2 sm:grid-cols-3 text-slate-600">
                <div>
                  <span className="font-semibold text-slate-800">Dependencies:</span>{" "}
                  {activePRD.content.dependencies.join(", ") || "None"}
                </div>
                <div>
                  <span className="font-semibold text-slate-800">Risks:</span>{" "}
                  {activePRD.content.risks.join(", ") || "None"}
                </div>
                <div>
                  <span className="font-semibold text-slate-800">Open Questions:</span>{" "}
                  {activePRD.content.open_questions.join(", ") || "None"}
                </div>
              </div>
            </div>
          </div>

          {isCurrentVersion && (
            <div className="rounded-lg border border-slate-200 bg-white p-3.5 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                  <ClipboardCheck className="h-3.5 w-3.5 text-emerald-600" />
                  Stakeholder Approval Gate (PRD v{activePRD.version_number})
                </span>
                {hasMaterialBlocking && (
                  <span className="inline-flex items-center gap-1 text-[11px] font-medium text-rose-700">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Final approval blocked until conflicts &amp; material gaps are resolved
                  </span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  value={approvalComments}
                  onChange={(e) => setApprovalComments(e.target.value)}
                  placeholder="Enter stakeholder approval/review comment..."
                  className="min-w-[240px] flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
                />
                <button
                  type="button"
                  disabled={
                    isWorking || hasMaterialBlocking || activePRD.approval_status === "approved"
                  }
                  onClick={() => handleDecision("approved")}
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-40"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Approve PRD
                </button>
                <button
                  type="button"
                  disabled={isWorking}
                  onClick={() => handleDecision("changes_requested")}
                  className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-40"
                >
                  Request Changes
                </button>
                <button
                  type="button"
                  disabled={isWorking}
                  onClick={() => handleDecision("rejected")}
                  className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-40"
                >
                  Reject
                </button>
              </div>
            </div>
          )}

          <div className="rounded-lg border border-slate-200 bg-white p-3.5 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                <Ticket className="h-3.5 w-3.5 text-indigo-600" />
                Actionable Engineering Tickets ({req.tickets.length})
              </span>
              {activePRD.approval_status === "approved" && req.tickets.length === 0 && (
                <button
                  type="button"
                  disabled={isWorking}
                  onClick={handleGenerateTickets}
                  className="rounded-lg bg-indigo-600 px-3 py-1 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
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
                    className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-indigo-700">
                        {t.ticket_key}
                      </span>
                      <span className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] uppercase text-slate-700">
                        {t.priority} • {t.status}
                      </span>
                    </div>
                    <p className="font-medium text-slate-900">{t.title}</p>
                    <p className="text-[11px] text-slate-500">{t.scope}</p>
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
