import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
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
  ShieldCheck,
  Sparkles,
  User,
  Wrench,
} from "lucide-react";
import { MarkdownRenderer } from "../components/MarkdownRenderer";
import { InvestigationPanel } from "../features/engineering/InvestigationPanel";
import { ResolutionValidationPanel } from "../features/governance/ResolutionValidationPanel";
import { ProductManagementPanel } from "../features/product/ProductManagementPanel";
import {
  createCase,
  getCaseDetail,
  listCases,
  retryAgentRun,
  submitFollowupMessage,
} from "../services/casesApi";
import type {
  AuthUser,
  CaseDetailData,
  CaseSummary,
  ProviderErrorNotice,
} from "../types/api";

interface WorkspacePageProps {
  selectedCaseId: string | null;
  onSelectCaseId: (caseId: string | null) => void;
  currentUser: AuthUser;
}

const DEMO_PROMPT_STARTERS = [
  {
    label: "Ambiguous Bug (Dashboard)",
    prompt: "The collection dashboard is showing incorrect numbers.",
  },
  {
    label: "Ambiguous Requirement (AI)",
    prompt: "We need AI to improve agent productivity.",
  },
  {
    label: "Policy vs Bug (7 PM Calls)",
    prompt: "The system is not allowing agents to call customers after 7 PM. Please fix this.",
  },
  {
    label: "Feature Request (Reports)",
    prompt: "All agents should be able to download customer collection reports.",
  },
];

function summarizeToolResult(result: Record<string, unknown> | null): string | null {
  if (!result) return null;
  if (typeof result.message === "string" && result.message) return result.message;
  if (typeof result.status === "string") return `status: ${result.status}`;
  if (typeof result.results_count === "number") return `${result.results_count} result(s) retrieved`;
  if (typeof result.classification === "string") return `classification -> ${result.classification}`;
  if (typeof result.case_status === "string") return `case_status -> ${result.case_status}`;
  if (typeof result.prd_version_id === "string")
    return `PRD v${String(result.version_number ?? "?")} (${String(result.approval_status ?? "draft")})`;
  if (typeof result.exit_code === "number")
    return `pytest exit=${result.exit_code} (${String(result.passed_count ?? 0)} passed / ${String(result.failed_count ?? 0)} failed)`;
  return null;
}

function formatActionableError(code: string, message: string): string {
  switch (code) {
    case "PROVIDER_RATE_LIMITED":
      return `${message} — Quota or rate limit reached; your case history is saved and you can retry shortly.`;
    case "PROVIDER_TIMEOUT":
      return `${message} — Provider timed out; use Retry / Run to resume safely from persisted state.`;
    case "TOKEN_BUDGET_REACHED":
      return `${message} — Run paused at token budget; persisted progress is intact and resumable.`;
    case "DOCKER_ISOLATION_UNAVAILABLE":
      return `${message} — Ensure Docker Desktop and resolveai-sandbox-runner:latest are running; host fallback is disabled for safety.`;
    case "UNRESOLVED_REQUIREMENT_CONFLICT":
      return `${message} — Resolve the conflicting stakeholder requirement before approving.`;
    case "STALE_PRD_VERSION":
      return `${message} — Refresh to load the latest PRD version before submitting decisions.`;
    default:
      return message;
  }
}

export function WorkspacePage({
  selectedCaseId,
  onSelectCaseId,
  currentUser,
}: WorkspacePageProps) {
  const [detail, setDetail] = useState<CaseDetailData | null>(null);
  const [recentCases, setRecentCases] = useState<CaseSummary[]>([]);
  const [loadingCase, setLoadingCase] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [newTitle, setNewTitle] = useState<string>("");
  const [newRequest, setNewRequest] = useState<string>("");
  const [newVisibility, setNewVisibility] = useState<"team" | "restricted">("team");
  const [followupText, setFollowupText] = useState<string>("");
  const [errorNotice, setErrorNotice] = useState<ProviderErrorNotice | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let active = true;
    listCases()
      .then((rows) => {
        if (active && Array.isArray(rows)) setRecentCases(rows);
      })
      .catch(() => {
        // Non-fatal in minimal test mocks
      });
    return () => {
      active = false;
    };
  }, [selectedCaseId]);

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

  const msgCount = detail?.active_conversation?.messages.length ?? 0;
  useEffect(() => {
    if (msgCount > 0 && messagesEndRef.current?.scrollIntoView) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [msgCount]);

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
        visibility: newVisibility,
      });
      setNewTitle("");
      setNewRequest("");
      onSelectCaseId(result.case.id);
      await refreshCase(result.case.id);
      if (result.provider_error) {
        setErrorNotice(result.provider_error);
      }
    } catch (err) {
      const typed = err as Error & { code?: string };
      setErrorNotice({
        code: typed.code ?? "CREATE_CASE_FAILED",
        message: typed.message || "Unable to create case",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSendFollowup(e?: FormEvent) {
    e?.preventDefault();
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
      const typed = err as Error & { code?: string };
      setErrorNotice({
        code: typed.code ?? "MESSAGE_FAILED",
        message: typed.message || "Failed to process message",
      });
      await refreshCase(detail.case.id).catch(() => undefined);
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
      await refreshCase(detail.case.id).catch(() => undefined);
    } finally {
      setSubmitting(false);
    }
  }

  function handleFollowupKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      void handleSendFollowup();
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
      {/* Header Controls & Quick Case Selector */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-slate-900">
              {caseData
                ? `${caseData.reference_code} — ${caseData.title}`
                : "Start a New Problem Intake"}
            </h2>
            {caseData && (
              <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700">
                {caseData.status}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            {caseData
              ? `Version ${caseData.version} • Requester: ${caseData.requester_identity} • Visibility: ${caseData.visibility ?? "team"}`
              : "Submit any ambiguous operational, product, or engineering problem in natural language."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {recentCases.length > 0 && (
            <select
              aria-label="Quick open existing case"
              value={selectedCaseId ?? ""}
              onChange={(e) => {
                setErrorNotice(null);
                onSelectCaseId(e.target.value || null);
              }}
              className="max-w-[230px] rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
            >
              <option value="">+ New Intake / Select Case...</option>
              {recentCases.map((rc) => (
                <option key={rc.id} value={rc.id}>
                  {rc.reference_code} ({rc.status}) — {rc.title.slice(0, 32)}
                </option>
              ))}
            </select>
          )}
          <span className="hidden rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-600 sm:inline-block">
            <span className="font-mono font-semibold text-indigo-700">{currentUser.email}</span> (
            {currentUser.role})
          </span>
          {caseData && (
            <>
              <button
                type="button"
                onClick={() => void refreshCase(caseData.id)}
                disabled={submitting || loadingCase}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loadingCase ? "animate-spin" : ""}`} />
                Refresh
              </button>
              <button
                type="button"
                onClick={() => {
                  onSelectCaseId(null);
                  setDetail(null);
                  setErrorNotice(null);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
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
          className="flex flex-col gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <div>
              <p className="font-semibold text-rose-900">
                Action Notice ({errorNotice.code})
              </p>
              <p className="mt-0.5 text-rose-700">
                {formatActionableError(errorNotice.code, errorNotice.message)}
              </p>
            </div>
          </div>
          {detail && (
            <button
              type="button"
              onClick={() => void handleRetryRun()}
              disabled={submitting}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-rose-300 bg-white px-3 py-1.5 font-medium text-rose-800 hover:bg-rose-100 disabled:opacity-50"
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
          className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs space-y-5"
        >
          <div>
            <label htmlFor="case-title" className="block text-xs font-semibold text-slate-700">
              Optional Title
            </label>
            <input
              id="case-title"
              type="text"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Leave blank to auto-derive from your request"
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="case-request" className="block text-xs font-semibold text-slate-700">
              Describe the problem or request
            </label>
            <textarea
              id="case-request"
              required
              rows={4}
              value={newRequest}
              onChange={(e) => setNewRequest(e.target.value)}
              placeholder='e.g., "The collection dashboard is showing incorrect numbers." or "We need AI to improve agent productivity."'
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 focus:outline-none"
            />
            <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500">
                <Sparkles className="h-3 w-3 text-indigo-500" />
                Demo Starters:
              </span>
              {DEMO_PROMPT_STARTERS.map((starter) => (
                <button
                  key={starter.label}
                  type="button"
                  onClick={() => setNewRequest(starter.prompt)}
                  className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] font-medium text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                >
                  {starter.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
              <span>Case Visibility:</span>
              <select
                aria-label="Case visibility"
                value={newVisibility}
                onChange={(e) => setNewVisibility(e.target.value as "team" | "restricted")}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              >
                <option value="team">Team Shared</option>
                <option value="restricted">Restricted (Owner &amp; Admin Only)</option>
              </select>
            </label>
            <button
              type="submit"
              disabled={submitting || newRequest.trim().length < 5}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-xs hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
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
        <div className="flex items-center justify-center rounded-xl border border-slate-200 bg-white p-12 text-sm text-slate-500 shadow-xs">
          <Loader2 className="mr-2 h-4 w-4 animate-spin text-indigo-600" />
          Loading persisted case state...
        </div>
      ) : (
        detail &&
        caseData && (
          <>
            <div className="grid gap-6 lg:grid-cols-12">
              {/* Left Split Panel: Conversation & Completed Tool History */}
              <div className="space-y-4 lg:col-span-7">
                <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                  <div className="mb-3 flex items-center justify-between border-b border-slate-100 pb-2.5">
                    <h3 className="text-sm font-semibold text-slate-900">
                      Persisted Conversation Thread
                    </h3>
                    <span className="text-xs text-slate-500">
                      {messages.length} message{messages.length === 1 ? "" : "s"}
                    </span>
                  </div>

                  <div className="space-y-3 max-h-[30rem] overflow-y-auto pr-1">
                    {messages.map((msg) => {
                      const isUser = msg.role === "user";
                      return (
                        <div
                          key={msg.id}
                          className={`rounded-xl border p-3.5 text-sm ${
                            isUser
                              ? "ml-4 border-indigo-200 bg-indigo-50/70 text-slate-900"
                              : "mr-4 border-slate-200 bg-slate-50/80 text-slate-900"
                          }`}
                        >
                          <div className="mb-1.5 flex items-center justify-between text-[11px] text-slate-500">
                            <span className="flex items-center gap-1.5 font-semibold text-slate-700">
                              {isUser ? (
                                <User className="h-3.5 w-3.5 text-indigo-600" />
                              ) : (
                                <Bot className="h-3.5 w-3.5 text-emerald-600" />
                              )}
                              {isUser ? msg.author_identity : `ResolveAI (${msg.author_identity})`}
                            </span>
                            <span className="font-mono">
                              #{msg.sequence_number} •{" "}
                              {new Date(msg.created_at).toLocaleTimeString()}
                            </span>
                          </div>
                          {isUser ? (
                            <p className="whitespace-pre-wrap leading-relaxed text-slate-800">
                              {msg.content}
                            </p>
                          ) : (
                            <MarkdownRenderer content={msg.content} />
                          )}
                        </div>
                      );
                    })}
                    {submitting && (
                      <div className="flex items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 p-3 text-xs text-indigo-800">
                        <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
                        <span>
                          Autonomous agent executing bounded reasoning &amp; authorised tools...
                          Existing conversation state is preserved.
                        </span>
                      </div>
                    )}
                    <div ref={messagesEndRef} />
                  </div>

                  <form
                    onSubmit={(e) => void handleSendFollowup(e)}
                    className="mt-4 space-y-2 border-t border-slate-100 pt-3"
                  >
                    <textarea
                      rows={2}
                      value={followupText}
                      onChange={(e) => setFollowupText(e.target.value)}
                      onKeyDown={handleFollowupKeyDown}
                      placeholder="Reply with additional context, answer clarification questions, or press Ctrl+Enter to submit..."
                      disabled={submitting}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 focus:outline-none disabled:bg-slate-50"
                    />
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] text-slate-400">
                        Press Ctrl+Enter to send • Duplicate submits disabled while running
                      </span>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => void handleRetryRun()}
                          disabled={submitting}
                          title="Re-run agent on current conversation"
                          className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                          Run / Resume
                        </button>
                        <button
                          type="submit"
                          disabled={submitting || !followupText.trim()}
                          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                        >
                          {submitting ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Send className="h-3.5 w-3.5" />
                          )}
                          {submitting ? "Running..." : "Send"}
                        </button>
                      </div>
                    </div>
                  </form>
                </section>

                {/* Completed Tool Execution History */}
                <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
                  <div className="mb-3 flex items-center justify-between">
                    <div>
                      <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                        <Wrench className="h-4 w-4 text-indigo-600" />
                        Tool Execution History
                      </h3>
                      <p className="text-[11px] text-slate-500">
                        Persisted tool invocations recorded after completed agent runs
                      </p>
                    </div>
                    <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-600">
                      {allToolTraces.length} call{allToolTraces.length === 1 ? "" : "s"}
                    </span>
                  </div>

                  {allToolTraces.length === 0 ? (
                    <p className="text-xs text-slate-500">
                      No tool calls recorded for this case yet.
                    </p>
                  ) : (
                    <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                      {allToolTraces.map((trace) => {
                        const resultSummary = summarizeToolResult(trace.result);
                        return (
                          <div
                            key={trace.id}
                            className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono font-semibold text-indigo-700">
                                {trace.tool_name}
                              </span>
                              <span className="flex items-center gap-2">
                                <span className="font-mono text-slate-500">
                                  {trace.duration_ms} ms
                                </span>
                                <span
                                  className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                                    trace.success
                                      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                      : "border-rose-200 bg-rose-50 text-rose-700"
                                  }`}
                                >
                                  {trace.success ? "OK" : "FAILED"}
                                </span>
                              </span>
                            </div>
                            {resultSummary && (
                              <p className="mt-1 text-slate-700">{resultSummary}</p>
                            )}
                            <details className="mt-1">
                              <summary className="cursor-pointer font-mono text-[11px] text-slate-500 hover:text-slate-700">
                                Inspect arguments &amp; output
                              </summary>
                              <pre className="mt-1 max-h-32 overflow-auto rounded border border-slate-200 bg-white p-2 font-mono text-[10px] text-slate-700">
                                {JSON.stringify({ args: trace.arguments, result: trace.result }, null, 2)}
                              </pre>
                            </details>
                            {trace.error_message && (
                              <p className="mt-1 text-rose-700">{trace.error_message}</p>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </section>
              </div>

              {/* Right Split Panel: Classification, Facts, Missing Info, Evidence */}
              <div className="space-y-4 lg:col-span-5">
                <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Workflow &amp; Classification
                    </span>
                    <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
                      {caseData.status}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                      <p className="text-slate-500">Classification</p>
                      <p className="mt-1 font-mono font-bold text-slate-900">
                        {caseData.current_classification}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-600">
                        {caseData.classification_provisional ? "Provisional" : "Confirmed"}
                        {latestClassification?.confidence != null
                          ? ` • conf ${(latestClassification.confidence * 100).toFixed(0)}%`
                          : ""}
                      </p>
                      {caseData.classification_subtype && (
                        <p className="mt-0.5 font-mono text-[10px] text-indigo-700">
                          {caseData.classification_subtype}
                        </p>
                      )}
                    </div>

                    <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                      <p className="text-slate-500">Latest Run Telemetry</p>
                      <p className="mt-1 font-mono font-bold text-slate-900">
                        {latestRun ? `${latestRun.latency_ms ?? 0} ms` : "—"}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-600">
                        {latestRun?.total_tokens != null
                          ? `${latestRun.total_tokens.toLocaleString()} tokens (${latestRun.model})`
                          : latestRun
                            ? `${latestRun.status} (${latestRun.model})`
                            : "No runs yet"}
                      </p>
                    </div>
                  </div>

                  {latestClassification && (
                    <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs">
                      <p className="font-semibold text-slate-800">Classification Rationale</p>
                      <p className="mt-1 leading-relaxed text-slate-600">
                        {latestClassification.rationale}
                      </p>
                    </div>
                  )}

                  {caseData.human_review_reason && (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                      <p className="flex items-center gap-1.5 font-semibold">
                        <ShieldCheck className="h-3.5 w-3.5 text-amber-700" />
                        Human Governance Review Requested
                      </p>
                      <p className="mt-1">{caseData.human_review_reason}</p>
                    </div>
                  )}

                  {detail && detail.classification_history.length > 1 && (
                    <div className="border-t border-slate-100 pt-2.5">
                      <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                        <History className="h-3.5 w-3.5 text-indigo-600" />
                        Classification Revision History ({detail.classification_history.length})
                      </p>
                      <ul className="space-y-1 text-[11px] text-slate-600">
                        {detail.classification_history.map((h) => (
                          <li key={h.id}>
                            <span className="font-mono font-semibold text-slate-800">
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
                <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs space-y-3">
                  <div>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-700">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      Established Facts ({caseData.established_facts.length})
                    </h3>
                    {caseData.established_facts.length === 0 ? (
                      <p className="mt-1.5 text-xs text-slate-500">None recorded yet.</p>
                    ) : (
                      <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-700">
                        {caseData.established_facts.map((fact, i) => (
                          <li key={i}>{fact}</li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div className="border-t border-slate-100 pt-3">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-700">
                      <Cpu className="h-3.5 w-3.5 text-amber-600" />
                      Missing Information / Open Questions ({caseData.missing_info.length})
                    </h3>
                    {caseData.missing_info.length === 0 ? (
                      <p className="mt-1.5 text-xs text-slate-500">
                        No open questions currently tracked.
                      </p>
                    ) : (
                      <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-amber-800">
                        {caseData.missing_info.map((item, i) => (
                          <li key={i}>{item}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                </section>

                {/* Evidence Panel distinguishing Claims vs Verified Evidence */}
                <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
                  <div className="mb-2.5 flex items-center justify-between">
                    <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                      <FileSearch className="h-4 w-4 text-indigo-600" />
                      Evidence Ledger ({detail?.evidence.length ?? 0})
                    </h3>
                    <span className="text-[11px] text-slate-500">Claim vs Verified</span>
                  </div>
                  {!detail || detail.evidence.length === 0 ? (
                    <p className="text-xs text-slate-500">No evidence recorded.</p>
                  ) : (
                    <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                      {detail.evidence.map((ev) => {
                        const isClaim = ev.verification_status === "unverified_user_claim";
                        return (
                          <div
                            key={ev.id}
                            className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-[11px] font-semibold text-slate-700">
                                {ev.evidence_type}
                              </span>
                              <span
                                className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                                  isClaim
                                    ? "border-amber-200 bg-amber-50 text-amber-800"
                                    : "border-emerald-200 bg-emerald-50 text-emerald-700"
                                }`}
                              >
                                {ev.verification_status}
                              </span>
                            </div>
                            <p className="mt-1 text-slate-700">{ev.content}</p>
                            <p className="mt-1 text-[10px] text-slate-500">
                              source: {ev.source} • provenance: {ev.provenance}
                            </p>
                          </div>
                        );
                      })}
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
            <ResolutionValidationPanel
              detail={detail}
              currentUserPermissions={currentUser.permissions}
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
