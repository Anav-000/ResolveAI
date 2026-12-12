import { CheckCircle2, Clock, Layers } from "lucide-react";
import { NAV_ITEMS } from "../components/navItems";
import { ConnectivityPanel } from "../features/health/ConnectivityPanel";
import type { SystemHealthState } from "../hooks/useSystemHealth";
import type { NavSectionId } from "../types/api";

interface OverviewPageProps {
  health: SystemHealthState;
  onNavigate: (id: NavSectionId) => void;
}

export function OverviewPage({ health, onNavigate }: OverviewPageProps) {
  const plannedModules = NAV_ITEMS.filter((item) => !item.implemented);

  return (
    <div className="space-y-6">
      <ConnectivityPanel health={health} />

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
