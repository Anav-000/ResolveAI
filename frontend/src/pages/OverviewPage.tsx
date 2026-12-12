import { useEffect, useState } from "react";
import { Activity, ArrowRight, CheckCircle2, Clock, Cpu, Layers } from "lucide-react";
import { NAV_ITEMS } from "../components/navItems";
import { ConnectivityPanel } from "../features/health/ConnectivityPanel";
import type { SystemHealthState } from "../hooks/useSystemHealth";
import { fetchProviderStatus } from "../services/casesApi";
import { fetchObservabilitySummary, listAuditEvents } from "../services/governanceApi";
import type {
  AuditEventItem,
  NavSectionId,
  ObservabilitySummaryData,
  ProviderStatusData,
} from "../types/api";

interface OverviewPageProps {
  health: SystemHealthState;
  onNavigate: (id: NavSectionId) => void;
}

export function OverviewPage({ health, onNavigate }: OverviewPageProps) {
  const [providerStatus, setProviderStatus] = useState<ProviderStatusData | null>(null);
  const [obsSummary, setObsSummary] = useState<ObservabilitySummaryData | null>(null);
  const [recentEvents, setRecentEvents] = useState<AuditEventItem[]>([]);
  const plannedModules = NAV_ITEMS.filter((item) => !item.implemented);
  const implementedModules = NAV_ITEMS.filter(
    (item) => item.implemented && item.id !== "overview"
  );

  useEffect(() => {
    let active = true;
    fetchProviderStatus(false)
      .then((res) => {
        if (active) setProviderStatus(res);
      })
      .catch(() => {
        if (active) setProviderStatus(null);
      });
    fetchObservabilitySummary()
      .then((res) => {
        if (active) setObsSummary(res);
      })
      .catch(() => {
        if (active) setObsSummary(null);
      });
    listAuditEvents()
      .then((rows) => {
        if (active && Array.isArray(rows)) setRecentEvents(rows.slice(0, 5));
      })
      .catch(() => {
        if (active) setRecentEvents([]);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <ConnectivityPanel health={health} />

      {obsSummary && obsSummary.total_cases !== undefined && (
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <button
            type="button"
            onClick={() => onNavigate("cases")}
            className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300"
          >
            <p className="text-xs font-medium text-slate-500">Persisted Cases</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{obsSummary.total_cases}</p>
            <p className="mt-1 text-[11px] text-slate-500">
              {obsSummary.open_conflicts ?? 0} open conflicts • {obsSummary.pending_approvals ?? 0} pending approvals
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate("tickets")}
            className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300"
          >
            <p className="text-xs font-medium text-slate-500">Tickets &amp; Follow-ups</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {obsSummary.open_tickets ?? 0} open
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              {obsSummary.blocked_tickets ?? 0} blocked • {obsSummary.overdue_follow_ups ?? 0} overdue follow-ups
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate("audit")}
            className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300"
          >
            <p className="text-xs font-medium text-slate-500">AI Runs &amp; Telemetry</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {obsSummary.agent_runs_completed ?? 0} / {obsSummary.agent_runs_total ?? 0} runs
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              {(obsSummary.total_tokens_consumed ?? 0).toLocaleString()} tokens • avg{" "}
              {obsSummary.avg_provider_latency_ms ?? "—"} ms
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate("knowledge")}
            className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300"
          >
            <p className="text-xs font-medium text-slate-500">Patches &amp; Knowledge</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {obsSummary.patches_passed ?? 0} passed / {obsSummary.patches_failed ?? 0} rolled back
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              {obsSummary.disputed_knowledge ?? 0} disputed KB • {obsSummary.proposed_knowledge ?? 0} proposed
            </p>
          </button>
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        {providerStatus && (
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-indigo-600" />
                <h2 className="text-sm font-semibold text-slate-900">LLM Provider Configuration</h2>
              </div>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                  providerStatus.configured && providerStatus.available
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                    : "border-amber-200 bg-amber-50 text-amber-800"
                }`}
              >
                {providerStatus.configured ? "Configured" : "Not Configured"}
              </span>
            </div>
            <p className="mt-2.5 text-xs text-slate-700">
              Provider: <span className="font-mono font-semibold">{providerStatus.provider}</span> •
              Model: <span className="font-mono font-semibold">{providerStatus.model}</span> •
              Tool Calling:{" "}
              <span className="font-mono font-semibold">
                {providerStatus.supports_tool_calling ? "Supported" : "No"}
              </span>
            </p>
            <p className="mt-1.5 text-xs text-slate-500">{providerStatus.message}</p>
          </section>
        )}

        <section
          className={`rounded-xl border border-slate-200 bg-white p-5 shadow-xs ${
            providerStatus ? "lg:col-span-7" : "lg:col-span-12"
          }`}
        >
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Activity className="h-4 w-4 text-indigo-600" />
              Recent Auditable Activity
            </h2>
            <button
              type="button"
              onClick={() => onNavigate("audit")}
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              View Full Audit Trail <ArrowRight className="h-3 w-3" />
            </button>
          </div>
          {recentEvents.length === 0 ? (
            <p className="mt-3 text-xs text-slate-500">
              No recent governance or run activity recorded yet.
            </p>
          ) : (
            <div className="mt-3 divide-y divide-slate-100">
              {recentEvents.map((ev) => (
                <div key={ev.id} className="flex items-center justify-between gap-3 py-2 text-xs">
                  <div className="min-w-0">
                    <span className="font-mono font-semibold text-slate-800">{ev.action}</span>
                    <span className="ml-2 text-slate-500">
                      {ev.actor_identity ?? "system"} • {ev.entity_type}
                    </span>
                  </div>
                  <span className="shrink-0 text-[11px] text-slate-400">
                    {new Date(ev.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-indigo-600" />
          <h2 className="text-base font-semibold text-slate-900">
            Platform Architecture &amp; Module Readiness
          </h2>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Modular monolith architecture with typed boundaries, SQLite + Alembic persistence, and
          human-gated workflows.
        </p>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {implementedModules.map((mod) => (
            <button
              key={mod.id}
              type="button"
              onClick={() => onNavigate(mod.id)}
              className="rounded-lg border border-slate-200 bg-slate-50/70 p-4 text-left transition hover:border-indigo-300 hover:bg-indigo-50/40"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-slate-900">{mod.label}</span>
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
                  <CheckCircle2 className="h-3 w-3" />
                  Live
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">{mod.description}</p>
            </button>
          ))}

          {plannedModules.map((mod) => (
            <button
              key={mod.id}
              type="button"
              onClick={() => onNavigate(mod.id)}
              className="rounded-lg border border-dashed border-slate-300 bg-slate-50/40 p-4 text-left transition hover:border-slate-400 hover:bg-slate-50"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-slate-800">{mod.label}</span>
                <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-500">
                  <Clock className="h-3 w-3" />
                  {mod.phase} Planned
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-500">{mod.description}</p>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
