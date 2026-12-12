import { FormEvent, useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  FileSearch,
  History,
  Loader2,
  Plus,
  RefreshCw,
  Send,
  User,
  Wrench,
} from "lucide-react";
import {
  createCase,
  getActiveActorEmail,
  getCaseDetail,
  retryAgentRun,
  setActiveActorEmail,
  submitFollowupMessage,
} from "../services/casesApi";
import { listTrustedActors } from "../services/productApi";
import { InvestigationPanel } from "../features/engineering/InvestigationPanel";
import { ProductManagementPanel } from "../features/product/ProductManagementPanel";
import type {
  CaseDetailData,
  ProviderErrorNotice,
  TrustedActorProfile,
} from "../types/api";

interface WorkspacePageProps {
  selectedCaseId: string | null;
  onSelectCaseId: (caseId: string | null) => void;
}

export function WorkspacePage({
  selectedCaseId,
  onSelectCaseId,
}: WorkspacePageProps) {
  const [detail, setDetail] = useState<CaseDetailData | null>(null);
  const [loadingCase, setLoadingCase] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [newTitle, setNewTitle] = useState<string>("");
  const [newRequest, setNewRequest] = useState<string>("");
  const [followupText, setFollowupText] = useState<string>("");
  const [errorNotice, setErrorNotice] = useState<ProviderErrorNotice | null>(null);
  const [actors, setActors] = useState<TrustedActorProfile[]>([]);
  const [selectedActor, setSelectedActor] = useState<string>(
    () => getActiveActorEmail() ?? ""
  );

  useEffect(() => {
    let active = true;
    listTrustedActors()
      .then((list) => {
        if (active) setActors(list);
      })
      .catch(() => {
        // Offline/test environments may omit trusted actors endpoint
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    async function load() {
      if (!selectedCaseId) {
        setDetail(null);
        return;
      }
      setLoadingCase(true);
      setErrorNotice(null);
      try {
        const loaded = await getCaseDetail(selectedCaseId);
        if (active) {
          setDetail(loaded);
          const latestRun = loaded.agent_runs[0];
          if (latestRun && latestRun.error_message) {
            setErrorNotice({
              code: latestRun.error_code ?? "AGENT_RUN_FAILED",
              message: latestRun.error_message,
            });
          }
        }
      } catch (err) {
        if (active) {
          setErrorNotice({
            code: "LOAD_CASE_FAILED",
            message: err instanceof Error ? err.message : "Failed to load case",
          });
        }
      } finally {
        if (active) setLoadingCase(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [selectedCaseId]);

  async function refreshCase(caseId: string) {
    const refreshed = await getCaseDetail(caseId);
    setDetail(refreshed);
  }

  async function handleCreateCase(e: FormEvent) {
    e.preventDefault();
    if (!newRequest.trim() || submitting) return;
    setSubmitting(true);
    setErrorNotice(null);
    try {
      const result = await createCase({
        request_text: newRequest.trim(),
        title: newTitle.trim() ? newTitle.trim() : undefined,
        run_agent: true,
      });
      setNewTitle("");
      setNewRequest("");
      onSelectCaseId(result.case.id);
      await refreshCase(result.case.id);
      if (result.provider_error) {
        setErrorNotice(result.provider_error);
      }
    } catch (err) {
      setErrorNotice({
        code: "CREATE_CASE_FAILED",
        message: err instanceof Error ? err.message : "Unable to create case",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSendFollowup(e: FormEvent) {
    e.preventDefault();
    if (!detail || !followupText.trim() || submitting) return;
    setSubmitting(true);
    setErrorNotice(null);
    try {
      const result = await submitFollowupMessage(detail.case.id, {
        content: followupText.trim(),
        conversation_id: detail.active_conversation?.id,
        run_agent: true,
      });
      setFollowupText("");
      await refreshCase(detail.case.id);
      if (result.provider_error) {
        setErrorNotice(result.provider_error);
      }
    } catch (err) {
      setErrorNotice({
        code: "MESSAGE_FAILED",
        message: err instanceof Error ? err.message : "Failed to send message",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRetryRun() {
    if (!detail || submitting) return;
    setSubmitting(true);
    setErrorNotice(null);
    try {
      await retryAgentRun(detail.case.id, detail.active_conversation?.id);
      await refreshCase(detail.case.id);
    } catch (err) {
      const typed = err as Error & { code?: string };
      setErrorNotice({
        code: typed.code ?? "RETRY_FAILED",
        message: typed.message || "Agent run failed",
      });
      await refreshCase(detail.case.id);
    } finally {
      setSubmitting(false);
    }
  }

  const caseData = detail?.case ?? null;
  const messages = detail?.active_conversation?.messages ?? [];
  const latestClassification =
    detail && detail.classification_history.length > 0
      ? detail.classification_history[detail.classification_history.length - 1]
      : null;
  const allToolTraces = detail?.agent_runs.flatMap((r) => r.tool_executions) ?? [];
  const latestRun = detail?.agent_runs[0] ?? null;

  return (
    <div className="space-y-6">
      {/* Header Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-100">
            {caseData
              ? `${caseData.reference_code} — ${caseData.title}`
              : "Start a New Problem Intake"}
          </h2>
          <p className="text-xs text-slate-400">
            {caseData
              ? `Persisted case version ${caseData.version} • Requester: ${caseData.requester_identity}`
              : "Submit any ambiguous operational, product, or engineering problem in natural language."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {actors.length > 0 && (
            <label className="flex items-center gap-1.5 text-xs text-slate-400">
              <span>Actor:</span>
              <select
                aria-label="Active Stakeholder Actor"
                value={selectedActor}
                onChange={(e) => {
                  setSelectedActor(e.target.value);
                  setActiveActorEmail(e.target.value || null);
                }}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-200"
              >
                <option value="">Default Dev Lead</option>
                {actors.map((a) => (
                  <option key={a.identity} value={a.identity}>
                    {a.display_name} ({a.role})
                  </option>
                ))}
              </select>
            </label>
          )}
          {caseData && (
            <>
              <button
                type="button"
                onClick={() => void refreshCase(caseData.id)}
                disabled={submitting || loadingCase}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <button
                type="button"
                onClick={() => {
                  onSelectCaseId(null);
                  setDetail(null);
                  setErrorNotice(null);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
              >
                <Plus className="h-3.5 w-3.5" />
                New Case
              </button>
            </>
          )}
        </div>
      </div>

      {errorNotice && (
        <div
          role="alert"
          className="flex flex-col gap-3 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <div>
              <p className="font-semibold">
                Provider / Execution Error ({errorNotice.code})
              </p>
              <p className="mt-0.5 text-rose-300/90">{errorNotice.message}</p>
            </div>
          </div>
          {caseData && (
            <button
              type="button"
              onClick={() => void handleRetryRun()}
              disabled={submitting}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-rose-400/40 bg-rose-500/20 px-3 py-1.5 text-xs font-medium text-rose-100 hover:bg-rose-500/30 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${submitting ? "animate-spin" : ""}`} />
              Retry Agent Run
            </button>
          )}
        </div>
      )}

      {!caseData && !loadingCase ? (
        <form
          onSubmit={(e) => void handleCreateCase(e)}
          className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4"
        >
          <div>
            <label
              htmlFor="case-title"
              className="block text-xs font-medium text-slate-300"
            >
              Optional Title
            </label>
            <input
              id="case-title"
              type="text"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Leave blank to auto-derive from your request"
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="case-request"
              className="block text-xs font-medium text-slate-300"
            >
              Describe the problem or request
            </label>
            <textarea
              id="case-request"
              required
              rows={4}
              value={newRequest}
              onChange={(e) => setNewRequest(e.target.value)}
              placeholder='e.g., "The collection dashboard is showing incorrect numbers." or "We need AI to improve agent productivity."'
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center justify-between">
            <p className="text-xs text-slate-400">
              ResolveAI persists your message first, then executes bounded LLM reasoning &amp; tools.
            </p>
            <button
              type="submit"
              disabled={submitting || newRequest.trim().length < 5}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Running Agent...
                </>
              ) : (
                <>
                  <Send className="h-4 w-4" />
                  Submit Case
                </>
              )}
            </button>
          </div>
        </form>
      ) : loadingCase ? (
        <div className="flex items-center justify-center rounded-xl border border-slate-800 bg-slate-900/60 p-10 text-sm text-slate-400">
          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
          Loading persisted case state...
        </div>
      ) : (
        detail && caseData && (
          <>
          <div className="grid gap-6 lg:grid-cols-12">
            {/* Left Column: Conversation & Follow-ups */}
            <div className="space-y-4 lg:col-span-7">
              <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-100">
                    Persistent Conversation
                  </h3>
                  <span className="text-xs text-slate-400">
                    {messages.length} message{messages.length === 1 ? "" : "s"}
                  </span>
                </div>

                <div className="space-y-3 max-h-[460px] overflow-y-auto pr-1">
                  {messages.map((msg) => {
                    const isUser = msg.role === "user";
                    return (
                      <div
                        key={msg.id}
                        className={`rounded-lg border p-3 text-sm ${
                          isUser
                            ? "border-indigo-500/30 bg-indigo-500/10 text-slate-100"
                            : "border-slate-800 bg-slate-950/70 text-slate-200"
                        }`}
                      >
                        <div className="mb-1.5 flex items-center justify-between text-[11px] text-slate-400">
                          <span className="flex items-center gap-1.5 font-medium">
                            {isUser ? (
                              <User className="h-3.5 w-3.5 text-indigo-400" />
                            ) : (
                              <Bot className="h-3.5 w-3.5 text-emerald-400" />
                            )}
                            {isUser ? msg.author_identity : `ResolveAI (${msg.author_identity})`}
                          </span>
                          <span>#{msg.sequence_number}</span>
                        </div>
                        <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                      </div>
                    );
                  })}
                </div>

                <form
                  onSubmit={(e) => void handleSendFollowup(e)}
                  className="mt-4 flex flex-col gap-2 border-t border-slate-800 pt-3 sm:flex-row"
                >
                  <input
                    type="text"
                    value={followupText}
                    onChange={(e) => setFollowupText(e.target.value)}
                    placeholder="Reply with additional context or answer clarification questions..."
                    disabled={submitting}
                    className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
                  />
                  <div className="flex gap-2">
                    <button
                      type="submit"
                      disabled={submitting || !followupText.trim()}
                      className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
                    >
                      {submitting ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Send className="h-3.5 w-3.5" />
                      )}
                      {submitting ? "Thinking..." : "Send"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleRetryRun()}
                      disabled={submitting}
                      title="Re-run agent on current conversation"
                      className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Run
                    </button>
                  </div>
                </form>
              </section>

              {/* Tool Execution Trace */}
              <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                    <Wrench className="h-4 w-4 text-indigo-400" />
                    Tool Execution Trace
                  </h3>
                  <span className="text-xs text-slate-400">
                    {allToolTraces.length} call{allToolTraces.length === 1 ? "" : "s"}
                  </span>
                </div>

                {allToolTraces.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No tool calls recorded for this case yet.
                  </p>
                ) : (
                  <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                    {allToolTraces.map((trace) => (
                      <div
                        key={trace.id}
                        className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-indigo-300">
                            {trace.tool_name}
                          </span>
                          <span className="flex items-center gap-2">
                            <span className="text-slate-400">{trace.duration_ms} ms</span>
                            <span
                              className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                                trace.success
                                  ? "bg-emerald-500/15 text-emerald-300"
                                  : "bg-rose-500/15 text-rose-300"
                              }`}
                            >
                              {trace.success ? "OK" : "FAILED"}
                            </span>
                          </span>
                        </div>
                        <p className="mt-1 truncate font-mono text-[11px] text-slate-400">
                          args: {JSON.stringify(trace.arguments)}
                        </p>
                        {trace.error_message && (
                          <p className="mt-1 text-rose-300">{trace.error_message}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>

            {/* Right Column: Classification, State, Facts, Missing Info, Evidence */}
            <div className="space-y-4 lg:col-span-5">
              {/* Workflow Status & Classification */}
              <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
                    Workflow &amp; Classification
                  </span>
                  <span className="rounded-full border border-indigo-500/30 bg-indigo-500/15 px-2.5 py-0.5 text-xs font-medium text-indigo-200">
                    {caseData.status}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                    <p className="text-slate-400">Classification</p>
                    <p className="mt-1 font-mono font-semibold text-slate-100">
                      {caseData.current_classification}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      {caseData.classification_provisional ? "Provisional" : "Confirmed"}
                      {caseData.classification_subtype
                        ? ` (${caseData.classification_subtype})`
                        : ""}
                    </p>
                  </div>

                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                    <p className="text-slate-400">Latest Run Telemetry</p>
                    <p className="mt-1 font-mono text-slate-100">
                      {latestRun ? `${latestRun.latency_ms ?? 0} ms` : "—"}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      {latestRun?.total_tokens != null
                        ? `${latestRun.total_tokens} tokens (${latestRun.model})`
                        : latestRun
                          ? `${latestRun.status} (${latestRun.model})`
                          : "No runs yet"}
                    </p>
                  </div>
                </div>

                {latestClassification && (
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
                    <p className="font-medium text-slate-300">Classification Rationale</p>
                    <p className="mt-1 text-slate-300/90 leading-relaxed">
                      {latestClassification.rationale}
                    </p>
                  </div>
                )}

                {caseData.human_review_reason && (
                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                    <p className="font-semibold">Human Review Requested</p>
                    <p className="mt-1">{caseData.human_review_reason}</p>
                  </div>
                )}

                {detail && detail.classification_history.length > 1 && (
                  <div className="border-t border-slate-800 pt-2">
                    <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-slate-300">
                      <History className="h-3.5 w-3.5 text-indigo-400" />
                      Revision History ({detail.classification_history.length})
                    </p>
                    <ul className="space-y-1 text-[11px] text-slate-400">
                      {detail.classification_history.map((h) => (
                        <li key={h.id}>
                          <span className="font-mono text-slate-300">
                            {h.previous_classification} → {h.new_classification}
                          </span>{" "}
                          ({h.is_provisional ? "provisional" : "confirmed"})
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </section>

              {/* Established Facts & Missing Info */}
              <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
                <div>
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                    Established Facts ({caseData.established_facts.length})
                  </h3>
                  {caseData.established_facts.length === 0 ? (
                    <p className="mt-1.5 text-xs text-slate-500">None recorded yet.</p>
                  ) : (
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-300">
                      {caseData.established_facts.map((fact, i) => (
                        <li key={i}>{fact}</li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="border-t border-slate-800 pt-3">
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                    <Cpu className="h-3.5 w-3.5 text-amber-400" />
                    Missing Information / Open Questions ({caseData.missing_info.length})
                  </h3>
                  {caseData.missing_info.length === 0 ? (
                    <p className="mt-1.5 text-xs text-slate-500">
                      No open questions currently tracked.
                    </p>
                  ) : (
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-amber-200/90">
                      {caseData.missing_info.map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </section>

              {/* Evidence Panel */}
              <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="mb-2.5 flex items-center justify-between">
                  <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
                    <FileSearch className="h-4 w-4 text-indigo-400" />
                    Evidence ({detail?.evidence.length ?? 0})
                  </h3>
                </div>
                {!detail || detail.evidence.length === 0 ? (
                  <p className="text-xs text-slate-500">No evidence recorded.</p>
                ) : (
                  <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                    {detail.evidence.map((ev) => (
                      <div
                        key={ev.id}
                        className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[11px] text-slate-300">
                            {ev.evidence_type}
                          </span>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                              ev.verification_status === "unverified_user_claim"
                                ? "bg-amber-500/15 text-amber-300"
                                : "bg-emerald-500/15 text-emerald-300"
                            }`}
                          >
                            {ev.verification_status}
                          </span>
                        </div>
                        <p className="mt-1 text-slate-300">{ev.content}</p>
                        <p className="mt-1 text-[11px] text-slate-500">
                          source: {ev.source} • provenance: {ev.provenance}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          </div>

          <InvestigationPanel
            detail={detail}
            busy={submitting || loadingCase}
            onRefresh={() => refreshCase(caseData.id)}
            onError={(code, message) => setErrorNotice({ code, message })}
          />
          <ProductManagementPanel
            detail={detail}
            busy={submitting || loadingCase}
            onRefresh={() => refreshCase(caseData.id)}
            onError={(code, message) => setErrorNotice({ code, message })}
          />
          </>
        )
      )}
    </div>
  );
}
