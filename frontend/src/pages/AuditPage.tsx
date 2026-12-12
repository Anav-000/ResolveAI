import { useEffect, useState } from "react";
import { Activity, RefreshCw, ShieldAlert } from "lucide-react";
import { fetchObservabilitySummary, listAuditEvents } from "../services/governanceApi";
import type { AuditEventItem, ObservabilitySummaryData } from "../types/api";

export function AuditPage() {
  const [events, setEvents] = useState<AuditEventItem[]>([]);
  const [summary, setSummary] = useState<ObservabilitySummaryData | null>(null);
  const [actionFilter, setActionFilter] = useState<string>("");
  const [entityFilter, setEntityFilter] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [evList, obs] = await Promise.all([
        listAuditEvents({
          action: actionFilter.trim() || undefined,
          entity_type: entityFilter.trim() || undefined,
        }),
        fetchObservabilitySummary(),
      ]);
      setEvents(evList);
      setSummary(obs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit telemetry");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">
            Audit Trail &amp; Platform Observability
          </h2>
          <p className="text-xs text-slate-400">
            Database-derived execution telemetry, security decisions, approvals, and state transitions.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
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

      {summary && (
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
            <p className="text-slate-400">Agent Runs</p>
            <p className="mt-1 text-xl font-semibold text-slate-100">
              {summary.agent_runs_completed} / {summary.agent_runs_total}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              {summary.agent_runs_failed} failed • {summary.tool_executions_total} tool calls
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
            <p className="text-slate-400">Token &amp; Latency Telemetry</p>
            <p className="mt-1 text-xl font-semibold text-slate-100">
              {summary.total_tokens_consumed.toLocaleString()} tok
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Avg latency: {summary.avg_provider_latency_ms ?? "N/A"} ms
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
            <p className="text-slate-400">Governance &amp; Patches</p>
            <p className="mt-1 text-xl font-semibold text-slate-100">
              {summary.open_conflicts} conflicts • {summary.pending_approvals} approvals
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Patches: {summary.patches_passed} passed / {summary.patches_failed} rolled back
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
            <p className="text-slate-400">Ownership &amp; Follow-ups</p>
            <p className="mt-1 text-xl font-semibold text-slate-100">
              {summary.open_tickets} open tickets ({summary.blocked_tickets} blocked)
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              {summary.overdue_follow_ups} overdue follow-ups • {summary.disputed_knowledge} disputed KB
            </p>
          </div>
        </section>
      )}

      <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-200">
            <ShieldAlert className="h-4 w-4 text-indigo-400" />
            Persisted Audit Log ({events.length})
          </h3>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <input
              type="text"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              placeholder="Filter action (e.g. auth, ticket)"
              className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-100"
            />
            <input
              type="text"
              value={entityFilter}
              onChange={(e) => setEntityFilter(e.target.value)}
              placeholder="Filter entity type"
              className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-100"
            />
            <button
              type="button"
              onClick={() => void load()}
              className="rounded bg-indigo-600 px-2.5 py-1 text-white hover:bg-indigo-500"
            >
              Apply
            </button>
          </div>
        </div>

        {loading ? (
          <p className="text-xs text-slate-400">Loading audit events...</p>
        ) : events.length === 0 ? (
          <p className="text-xs text-slate-400">No audit events recorded yet.</p>
        ) : (
          <div className="space-y-2 max-h-[34rem] overflow-y-auto pr-1">
            {events.map((ev) => (
              <div
                key={ev.id}
                className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 font-mono font-semibold text-indigo-300">
                    <Activity className="h-3 w-3" />
                    {ev.action}
                  </span>
                  <span className="text-[11px] text-slate-400">
                    {new Date(ev.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="text-slate-300">
                  Actor: <span className="font-mono">{ev.actor_identity ?? "system"}</span> • Entity:{" "}
                  <span className="font-mono">
                    {ev.entity_type}:{ev.entity_id ?? "-"}
                  </span>
                  {(ev.previous_state || ev.new_state) && (
                    <span>
                      {" "}
                      • State: {ev.previous_state ?? "-"} → {ev.new_state ?? "-"}
                    </span>
                  )}
                </p>
                {ev.details && Object.keys(ev.details).length > 0 && (
                  <pre className="overflow-x-auto rounded bg-slate-900/90 p-2 text-[11px] text-slate-400">
                    {JSON.stringify(ev.details)}
                  </pre>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
