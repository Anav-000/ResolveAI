import { AlertTriangle, CheckCircle2, Database, RefreshCw, Server, XCircle } from "lucide-react";
import type { SystemHealthState } from "../../hooks/useSystemHealth";

interface ConnectivityPanelProps {
  health: SystemHealthState;
}

export function ConnectivityPanel({ health }: ConnectivityPanelProps) {
  const dbConnected = Boolean(health.readiness?.database.connected);
  const apiAlive = health.apiReachable && health.liveness?.status === "alive";
  const systemReady = apiAlive && dbConnected && health.readiness?.status === "ready";

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Platform Health &amp; Persistence Connectivity
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Verified live via{" "}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700 border border-slate-200">
              {health.apiBaseUrl}/api/v1/health/live
            </code>{" "}
            and{" "}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700 border border-slate-200">
              /ready
            </code>
          </p>
        </div>

        <button
          type="button"
          onClick={health.refresh}
          disabled={health.loading}
          className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${health.loading ? "animate-spin" : ""}`} />
          {health.loading ? "Checking..." : "Refresh Health"}
        </button>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <Server className="h-4 w-4 text-indigo-600" />
              FastAPI Liveness
            </span>
            {apiAlive ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Alive
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-700">
                <XCircle className="h-3.5 w-3.5" />
                Unreachable
              </span>
            )}
          </div>

          <dl className="mt-3 space-y-1.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-500">Service</dt>
              <dd className="font-mono text-slate-800">{health.liveness?.service ?? "—"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Version</dt>
              <dd className="font-mono text-slate-800">{health.liveness?.version ?? "—"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Environment</dt>
              <dd className="font-mono text-slate-800">{health.liveness?.environment ?? "—"}</dd>
            </div>
          </dl>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <Database className="h-4 w-4 text-indigo-600" />
              Database Readiness
            </span>
            {dbConnected ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Connected
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-700">
                <XCircle className="h-3.5 w-3.5" />
                Disconnected
              </span>
            )}
          </div>

          <dl className="mt-3 space-y-1.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-500">Dialect</dt>
              <dd className="font-mono text-slate-800">{health.readiness?.database.dialect ?? "—"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Query Latency</dt>
              <dd className="font-mono text-slate-800">
                {health.readiness?.database.connected
                  ? `${health.readiness.database.latency_ms} ms`
                  : "—"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Readiness</dt>
              <dd className="font-mono text-slate-800">{health.readiness?.status ?? "—"}</dd>
            </div>
          </dl>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              System Summary
            </span>
            {systemReady ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                Ready
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
                Degraded
              </span>
            )}
          </div>

          <p className="mt-3 text-xs leading-relaxed text-slate-600">
            {systemReady
              ? "FastAPI orchestration, SQLite persistence, and isolated runtime guards are online."
              : "Backend API or database readiness check has not passed yet."}
          </p>

          {health.lastCheckedAt && (
            <p className="mt-3 text-[11px] text-slate-500">
              Last polled: {new Date(health.lastCheckedAt).toLocaleTimeString()}
            </p>
          )}
        </div>
      </div>

      {health.errorMessage && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-2.5 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          <div>
            <p className="font-semibold">Connectivity Error</p>
            <p className="mt-0.5 text-rose-600">{health.errorMessage}</p>
          </div>
        </div>
      )}
    </section>
  );
}
