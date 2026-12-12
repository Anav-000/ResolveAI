import { useEffect, useState } from "react";
import { CheckCircle2, Clock, Cpu, Layers } from "lucide-react";
import { NAV_ITEMS } from "../components/navItems";
import { ConnectivityPanel } from "../features/health/ConnectivityPanel";
import type { SystemHealthState } from "../hooks/useSystemHealth";
import { fetchProviderStatus } from "../services/casesApi";
import { fetchObservabilitySummary } from "../services/governanceApi";
import type {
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
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <ConnectivityPanel health={health} />

      {obsSummary && obsSummary.total_cases !== undefined && (
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
            <p className="text-slate-400">Persisted Cases</p>
            <p className="mt-1 text-lg font-semibold text-slate-100">{obsSummary.total_cases}</p>
            <p className="text-[11px] text-slate-400">
              {obsSummary.open_conflicts ?? 0} open conflicts • {obsSummary.pending_approvals ?? 0} pending approvals
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
            <p className="text-slate-400">Tickets &amp; Follow-ups</p>
            <p className="mt-1 text-lg font-semibold text-slate-100">
              {obsSummary.open_tickets ?? 0} tickets
            </p>
            <p className="text-[11px] text-slate-400">
              {obsSummary.pending_follow_ups ?? 0} follow-ups ({obsSummary.overdue_follow_ups ?? 0} overdue)
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
            <p className="text-slate-400">AI Runs &amp; Tokens</p>
            <p className="mt-1 text-lg font-semibold text-slate-100">
              {obsSummary.agent_runs_completed ?? 0} / {obsSummary.agent_runs_total ?? 0} runs
            </p>
            <p className="text-[11px] text-slate-400">
              {(obsSummary.total_tokens_consumed ?? 0).toLocaleString()} tokens
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
            <p className="text-slate-400">Knowledge Governance</p>
            <p className="mt-1 text-lg font-semibold text-slate-100">
              {obsSummary.disputed_knowledge ?? 0} disputed
            </p>
            <p className="text-[11px] text-slate-400">
              {obsSummary.proposed_knowledge ?? 0} proposed review(s)
            </p>
          </div>
        </section>
      )}

      {providerStatus && (
        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-indigo-400" />
              <h2 className="text-base font-semibold text-slate-100">
                LLM Provider Configuration
              </h2>
            </div>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                providerStatus.configured && providerStatus.available
                  ? "bg-emerald-500/15 text-emerald-300"
                  : "bg-amber-500/15 text-amber-300"
              }`}
            >
              {providerStatus.configured ? "Configured" : "Not Configured"}
            </span>
          </div>
          <p className="mt-2 text-xs text-slate-300">
            Provider: <span className="font-mono">{providerStatus.provider}</span> • Model:{" "}
            <span className="font-mono">{providerStatus.model}</span> • Tool Calling:{" "}
            <span className="font-mono">
              {providerStatus.supports_tool_calling ? "Supported" : "No"}
            </span>
          </p>
          <p className="mt-1 text-xs text-slate-400">{providerStatus.message}</p>
        </section>
      )}

      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-indigo-400" />
          <h2 className="text-base font-semibold text-slate-100">
            Platform Architecture &amp; Module Readiness
          </h2>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Modular monolith architecture with typed boundaries, SQLite + Alembic persistence, and
          explicit implementation phase gates.
        </p>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-slate-100">Core Foundation</span>
              <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                <CheckCircle2 className="h-3 w-3" />
                Implemented (Phase 0)
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-300">
              FastAPI service, Pydantic v2 settings, structured JSON logging, SQLAlchemy 2.x +
              Alembic migrations, standard API envelopes, and React/Vite shell.
            </p>
          </div>

          {implementedModules.map((mod) => (
            <button
              key={mod.id}
              type="button"
              onClick={() => onNavigate(mod.id)}
              className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4 text-left transition hover:bg-emerald-500/10"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-slate-100">{mod.label}</span>
                <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                  <CheckCircle2 className="h-3 w-3" />
                  Live ({mod.phase})
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-300">{mod.description}</p>
            </button>
          ))}

          {plannedModules.map((mod) => (
            <button
              key={mod.id}
              type="button"
              onClick={() => onNavigate(mod.id)}
              className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-left transition hover:border-slate-700 hover:bg-slate-900"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-slate-200">{mod.label}</span>
                <span className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-400">
                  <Clock className="h-3 w-3" />
                  Planned ({mod.phase})
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-400">{mod.description}</p>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
