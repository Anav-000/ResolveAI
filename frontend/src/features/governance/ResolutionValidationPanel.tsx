import { FormEvent, useEffect, useState } from "react";
import { CheckCircle2, MessageSquarePlus, RotateCcw, ShieldCheck } from "lucide-react";
import {
  decideResolutionValidation,
  getCaseResolutionOverview,
  reopenCase,
  requestResolutionValidation,
  submitAgentFeedback,
} from "../../services/governanceApi";
import type { CaseDetailData, CaseResolutionOverview } from "../../types/api";

interface ResolutionValidationPanelProps {
  detail: CaseDetailData;
  currentUserPermissions: string[];
  busy: boolean;
  onRefresh: () => Promise<void>;
  onError: (code: string, message: string) => void;
}

export function ResolutionValidationPanel({
  detail,
  currentUserPermissions,
  busy,
  onRefresh,
  onError,
}: ResolutionValidationPanelProps) {
  const [overview, setOverview] = useState<CaseResolutionOverview | null>(null);
  const [expectedOutcome, setExpectedOutcome] = useState<string>("");
  const [observedOutcome, setObservedOutcome] = useState<string>("");
  const [completionEvidence, setCompletionEvidence] = useState<string>("");
  const [validationNotes, setValidationNotes] = useState<string>("");
  const [reopenReason, setReopenReason] = useState<string>("");
  const [feedbackRating, setFeedbackRating] = useState<
    "helpful" | "needs_improvement" | "incorrect"
  >("helpful");
  const [feedbackComment, setFeedbackComment] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);

  const canRequestVal = currentUserPermissions.includes("resolution:request");
  const canValidate = currentUserPermissions.includes("resolution:validate");
  const canReopen = currentUserPermissions.includes("cases:reopen");

  async function loadOverview() {
    try {
      setOverview(await getCaseResolutionOverview(detail.case.id));
    } catch {
      // Non-fatal in minimal test mocks
    }
  }

  useEffect(() => {
    void loadOverview();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail.case.id, detail.case.status, detail.case.version]);

  async function handleRequestValidation(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await requestResolutionValidation(detail.case.id, {
        expected_outcome: expectedOutcome,
        observed_outcome: observedOutcome,
        completion_evidence: completionEvidence,
        is_sandbox_validation: true,
      });
      setExpectedOutcome("");
      setObservedOutcome("");
      setCompletionEvidence("");
      await onRefresh();
      await loadOverview();
    } catch (err) {
      const typed = err as Error & { code?: string };
      onError(typed.code ?? "VALIDATION_REQUEST_FAILED", typed.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDecision(validationId: string, decision: "accepted" | "rejected") {
    setSubmitting(true);
    try {
      await decideResolutionValidation(detail.case.id, validationId, {
        decision,
        validation_notes:
          validationNotes.trim() || `${decision} by stakeholder after reviewing evidence`,
        publish_approved_learning: false,
      });
      setValidationNotes("");
      await onRefresh();
      await loadOverview();
    } catch (err) {
      const typed = err as Error & { code?: string };
      onError(typed.code ?? "VALIDATION_DECISION_FAILED", typed.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReopen(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await reopenCase(detail.case.id, reopenReason, true);
      setReopenReason("");
      await onRefresh();
      await loadOverview();
    } catch (err) {
      const typed = err as Error & { code?: string };
      onError(typed.code ?? "REOPEN_FAILED", typed.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleFeedback(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await submitAgentFeedback(detail.case.id, {
        rating: feedbackRating,
        comment: feedbackComment,
      });
      setFeedbackComment("");
      await loadOverview();
    } catch (err) {
      const typed = err as Error & { code?: string };
      onError(typed.code ?? "FEEDBACK_FAILED", typed.message);
    } finally {
      setSubmitting(false);
    }
  }

  const isDisabled = busy || submitting;

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
          <ShieldCheck className="h-4 w-4 text-emerald-600" />
          Resolution Validation, Ownership &amp; Continuous Learning
        </h3>
        <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-600">
          <span>Owner: {detail.case.owner_identity ?? detail.case.requester_identity}</span>
          <span>•</span>
          <span>Visibility: {detail.case.visibility ?? "team"}</span>
          {detail.case.resolution_status && (
            <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-semibold text-emerald-700">
              {detail.case.resolution_status}
            </span>
          )}
        </div>
      </div>

      {overview?.validations && overview.validations.length > 0 && (
        <div className="space-y-2">
          {overview.validations.map((val) => (
            <div
              key={val.id}
              className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-800">
                  Validation Gate ({val.is_sandbox_validation ? "Sandbox Verified" : "Production"})
                </span>
                <span className="rounded border border-slate-200 bg-white px-2 py-0.5 uppercase font-semibold text-slate-700">
                  {val.status}
                </span>
              </div>
              <p className="text-slate-700">
                <span className="font-medium text-slate-500">Expected:</span> {val.expected_outcome}
              </p>
              {val.observed_outcome && (
                <p className="text-slate-700">
                  <span className="font-medium text-slate-500">Observed:</span> {val.observed_outcome}
                </p>
              )}
              {val.completion_evidence && (
                <p className="text-slate-600">
                  <span className="font-medium text-slate-500">Evidence:</span>{" "}
                  {val.completion_evidence}
                </p>
              )}
              {val.validator_identity && (
                <p className="font-medium text-emerald-700">
                  Decided by {val.validator_identity}: {val.validation_notes}
                </p>
              )}
              {val.status === "pending" && canValidate && (
                <div className="space-y-2 pt-2 border-t border-slate-200">
                  <input
                    type="text"
                    value={validationNotes}
                    onChange={(e) => setValidationNotes(e.target.value)}
                    placeholder="Validation notes..."
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
                  />
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={isDisabled}
                      onClick={() => void handleDecision(val.id, "accepted")}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-medium text-white hover:bg-emerald-700"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Accept &amp; Close Case
                    </button>
                    <button
                      type="button"
                      disabled={isDisabled}
                      onClick={() => void handleDecision(val.id, "rejected")}
                      className="rounded-lg border border-rose-300 bg-rose-50 px-3 py-1.5 font-medium text-rose-700 hover:bg-rose-100"
                    >
                      Reject &amp; Keep Open
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {detail.case.status !== "resolved" && canRequestVal && (
        <form
          onSubmit={handleRequestValidation}
          className="grid gap-2 border-t border-slate-100 pt-3 sm:grid-cols-3"
        >
          <input
            type="text"
            required
            minLength={5}
            value={expectedOutcome}
            onChange={(e) => setExpectedOutcome(e.target.value)}
            placeholder="Expected outcome..."
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
          />
          <input
            type="text"
            required
            minLength={5}
            value={observedOutcome}
            onChange={(e) => setObservedOutcome(e.target.value)}
            placeholder="Observed outcome..."
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
          />
          <div className="flex gap-2">
            <input
              type="text"
              required
              minLength={5}
              value={completionEvidence}
              onChange={(e) => setCompletionEvidence(e.target.value)}
              placeholder="Completion evidence..."
              className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
            />
            <button
              type="submit"
              disabled={isDisabled}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              Request Validation
            </button>
          </div>
        </form>
      )}

      {detail.case.status === "resolved" && canReopen && (
        <form onSubmit={handleReopen} className="flex gap-2 border-t border-slate-100 pt-3">
          <input
            type="text"
            required
            minLength={5}
            value={reopenReason}
            onChange={(e) => setReopenReason(e.target.value)}
            placeholder="Reason for reopening case..."
            className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
          />
          <button
            type="submit"
            disabled={isDisabled}
            className="inline-flex items-center gap-1 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 font-medium text-amber-800 hover:bg-amber-100"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reopen Case
          </button>
        </form>
      )}

      <form
        onSubmit={handleFeedback}
        className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3"
      >
        <MessageSquarePlus className="h-3.5 w-3.5 text-slate-400" />
        <select
          value={feedbackRating}
          onChange={(e) =>
            setFeedbackRating(e.target.value as "helpful" | "needs_improvement" | "incorrect")
          }
          className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-slate-800"
        >
          <option value="helpful">Helpful</option>
          <option value="needs_improvement">Needs Improvement</option>
          <option value="incorrect">Incorrect</option>
        </select>
        <input
          type="text"
          required
          minLength={3}
          value={feedbackComment}
          onChange={(e) => setFeedbackComment(e.target.value)}
          placeholder="Record human feedback on agent resolution..."
          className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-slate-900"
        />
        <button
          type="submit"
          disabled={isDisabled}
          className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1 font-medium text-slate-700 hover:bg-slate-100"
        >
          Save Feedback
        </button>
      </form>
    </section>
  );
}
