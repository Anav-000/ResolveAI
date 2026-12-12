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
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-sm">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-100">
            Live Backend &amp; Database Connectivity
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Polled directly from{" "}
            <code className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-200">
              {health.apiBaseUrl}/api/v1/health/live
            </code>{" "}
            and{" "}
            <code className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-200">/ready</code>
          </p>
        </div>

        <button
          type="button"
          onClick={health.refresh}
          disabled={health.loading}
          className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${health.loading ? "animate-spin" : ""}`} />
          {health.loading ? "Checking..." : "Refresh Health"}
        </button>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-3">
        {/* API Liveness Card */}
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-slate-400">
              <Server className="h-4 w-4 text-indigo-400" />
              FastAPI Liveness
            </span>
            {apiAlive ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-xs font-medium text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Alive
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2 py-0.5 text-xs font-medium text-rose-300">
                <XCircle className="h-3.5 w-3.5" />
                Unreachable
              </span>
            )}
          </div>

          <dl className="mt-3 space-y-1.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-400">Service</dt>
              <dd className="font-mono text-slate-200">{health.liveness?.service ?? "—"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Version</dt>
              <dd className="font-mono text-slate-200">{health.liveness?.version ?? "—"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Environment</dt>
              <dd className="font-mono text-slate-200">{health.liveness?.environment ?? "—"}</dd>
            </div>
          </dl>
        </div>

        {/* Database Readiness Card */}
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-slate-400">
              <Database className="h-4 w-4 text-indigo-400" />
              Database Readiness
            </span>
            {dbConnected ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-xs font-medium text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Connected
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2 py-0.5 text-xs font-medium text-rose-300">
                <XCircle className="h-3.5 w-3.5" />
                Disconnected
              </span>
            )}
          </div>

          <dl className="mt-3 space-y-1.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-400">Dialect</dt>
              <dd className="font-mono text-slate-200">
                {health.readiness?.database.dialect ?? "—"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Query Latency</dt>
              <dd className="font-mono text-slate-200">
                {health.readiness ? `${health.readiness.database.latency_ms} ms` : "—"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Readiness Status</dt>
              <dd className="font-mono text-slate-200">{health.readiness?.status ?? "—"}</dd>
            </div>
          </dl>
        </div>

        {/* Diagnostics / Request Envelope Card */}
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Overall Status
            </span>
            {systemReady ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-xs font-medium text-emerald-300">
                Ready
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-xs font-medium text-amber-300">
                Degraded
              </span>
            )}
          </div>

          <dl className="mt-3 space-y-1.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-slate-400">Request ID</dt>
              <dd className="truncate font-mono text-slate-200" title={health.requestId ?? undefined}>
                {health.requestId ?? "—"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-slate-400">Last Checked</dt>
              <dd className="truncate font-mono text-slate-200">
                {health.lastCheckedAt
                  ? new Date(health.lastCheckedAt).toLocaleTimeString()
                  : "—"}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {health.errorMessage && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-2.5 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div>
            <p className="font-medium">Connectivity Issue Detected</p>
            <p className="mt-0.5 text-rose-300/90">{health.errorMessage}</p>
          </div>
        </div>
      )}
    </section>
  );
}
