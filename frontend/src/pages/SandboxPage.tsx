import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  PhoneCall,
  RefreshCw,
  RotateCcw,
  ScrollText,
  XCircle,
} from "lucide-react";
import {
  checkSandboxCallingEligibility,
  fetchSandboxDashboard,
  fetchSandboxHealth,
  fetchSandboxLogs,
  fetchSandboxPayments,
  resetSandboxFixtures,
  type SandboxCallingResult,
  type SandboxDashboardSummary,
  type SandboxHealth,
  type SandboxLogEntry,
  type SandboxPaymentItem,
} from "../services/sandboxApi";

export function SandboxPage() {
  const [health, setHealth] = useState<SandboxHealth | null>(null);
  const [dashboard, setDashboard] = useState<SandboxDashboardSummary | null>(null);
  const [payments, setPayments] = useState<SandboxPaymentItem[]>([]);
  const [logs, setLogs] = useState<SandboxLogEntry[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>("2026-12-11");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Calling eligibility checker state
  const [agentRole, setAgentRole] = useState<string>("agent");
  const [timezoneName, setTimezoneName] = useState<string>("Asia/Kolkata");
  const [localTimeIso, setLocalTimeIso] = useState<string>("2026-12-11T19:05:00+05:30");
  const [callingResult, setCallingResult] = useState<SandboxCallingResult | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [h, d, p, l] = await Promise.all([
        fetchSandboxHealth(),
        fetchSandboxDashboard(selectedDate),
        fetchSandboxPayments({
          date: selectedDate,
          status: statusFilter || undefined,
        }),
        fetchSandboxLogs(15),
      ]);
      setHealth(h);
      setDashboard(d);
      setPayments(p.items);
      setLogs(l.entries);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sandbox state");
    } finally {
      setLoading(false);
    }
  }, [selectedDate, statusFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleCallingCheck(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await checkSandboxCallingEligibility({
        agent_role: agentRole,
        customer_timezone: timezoneName,
        local_time_iso: localTimeIso || undefined,
      });
      setCallingResult(res);
      const l = await fetchSandboxLogs(15);
      setLogs(l.entries);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Calling check failed");
    }
  }

  async function handleReset() {
    setError(null);
    try {
      await resetSandboxFixtures();
      setCallingResult(null);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sandbox reset failed");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-amber-300">
            Fictional Demonstration Sandbox — Sample Synthetic Data Only
          </p>
          <p className="mt-0.5 text-xs text-slate-300">
            Isolated from ResolveAI&apos;s platform database. Baseline intentionally contains
            reproducible defects for autonomous investigation in per-case workspaces.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void loadAll()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => void handleReset()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-500/25"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Sandbox Fixtures
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
          {error}
        </div>
      )}

      {/* Health & Date Controls */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 flex flex-wrap items-center justify-between gap-4 text-xs">
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5 font-medium text-slate-200">
            <Database className="h-4 w-4 text-indigo-400" />
            Sandbox Health:{" "}
            <span className="text-emerald-300">{health?.status ?? "checking..."}</span>
          </span>
          <span className="text-slate-400">
            Calling Window:{" "}
            <span className="font-mono text-slate-200">
              {health?.calling_window ?? "08:00-19:00"} ({health?.timezone ?? "Asia/Kolkata"})
            </span>
          </span>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="sb-date" className="text-slate-400">
            Reporting Date:
          </label>
          <select
            id="sb-date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-100"
          >
            <option value="2026-12-11">2026-12-11 (Bug A Demo Day)</option>
            <option value="2026-12-10">2026-12-10</option>
          </select>
        </div>
      </section>

      {/* Collection Dashboard */}
      {dashboard && (
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs text-slate-400">Daily Collected (Baseline App)</p>
            <p className="mt-1 text-xl font-bold font-mono text-slate-100">
              INR {dashboard.daily_collected_inr}
            </p>
            <p className="mt-1 text-[11px] text-slate-400">
              Count: {dashboard.successful_payment_count} payments
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs text-slate-400">Reversed Payments</p>
            <p className="mt-1 text-xl font-bold font-mono text-rose-300">
              INR {dashboard.reversed_payment_inr}
            </p>
            <p className="mt-1 text-[11px] text-slate-400">
              Count: {dashboard.reversed_payment_count} ACH reversals
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs text-slate-400">Pending Clearing</p>
            <p className="mt-1 text-xl font-bold font-mono text-amber-300">
              INR {dashboard.pending_payment_inr}
            </p>
            <p className="mt-1 text-[11px] text-slate-400">
              Count: {dashboard.pending_payment_count} pending
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs text-slate-400">Refunded</p>
            <p className="mt-1 text-xl font-bold font-mono text-slate-200">
              INR {dashboard.refunded_payment_inr}
            </p>
            <p className="mt-1 text-[11px] text-slate-400">
              Delinquent Base: INR {dashboard.total_delinquent_principal_inr}
            </p>
          </div>
        </section>
      )}

      {/* Calling Eligibility Policy Checker + Payment Records */}
      <div className="grid gap-6 lg:grid-cols-12">
        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3 lg:col-span-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <PhoneCall className="h-4 w-4 text-indigo-400" />
            Outbound Calling Policy Checker
          </h3>
          <p className="text-xs text-slate-400">
            Tests fictional org policy allowing outbound collection calls strictly between 08:00
            and 19:00 (7:00 PM) local customer time.
          </p>

          <form onSubmit={(e) => void handleCallingCheck(e)} className="space-y-3 text-xs">
            <div>
              <label htmlFor="call-role" className="block text-slate-300">
                Caller Role
              </label>
              <select
                id="call-role"
                value={agentRole}
                onChange={(e) => setAgentRole(e.target.value)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-100"
              >
                <option value="agent">agent</option>
                <option value="senior_agent">senior_agent</option>
                <option value="supervisor">supervisor</option>
                <option value="viewer">viewer (ineligible)</option>
              </select>
            </div>
            <div>
              <label htmlFor="call-tz" className="block text-slate-300">
                Customer Timezone
              </label>
              <input
                id="call-tz"
                type="text"
                value={timezoneName}
                onChange={(e) => setTimezoneName(e.target.value)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-100"
              />
            </div>
            <div>
              <label htmlFor="call-time" className="block text-slate-300">
                Local Time (ISO-8601)
              </label>
              <input
                id="call-time"
                type="text"
                value={localTimeIso}
                onChange={(e) => setLocalTimeIso(e.target.value)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-slate-100"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-500"
            >
              Check Calling Eligibility
            </button>
          </form>

          {callingResult && (
            <div
              className={`rounded-lg border p-3 text-xs ${
                callingResult.allowed
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                  : "border-rose-500/40 bg-rose-500/10 text-rose-200"
              }`}
            >
              <p className="flex items-center gap-1.5 font-semibold">
                {callingResult.allowed ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                ) : (
                  <XCircle className="h-4 w-4 text-rose-400" />
                )}
                {callingResult.reason_code}
              </p>
              <p className="mt-1">{callingResult.message}</p>
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-100">
              Synthetic Payment Ledger ({payments.length})
            </h3>
            <select
              aria-label="Filter payments by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-100"
            >
              <option value="">All Statuses</option>
              <option value="settled">settled</option>
              <option value="reversed">reversed</option>
              <option value="pending">pending</option>
              <option value="refunded">refunded</option>
            </select>
          </div>

          <div className="overflow-x-auto max-h-72">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Ref</th>
                  <th className="py-2 pr-3">Account</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Method</th>
                  <th className="py-2 text-right">Amount (INR)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {payments.map((p) => (
                  <tr key={p.payment_id}>
                    <td className="py-2 pr-3 font-mono text-slate-200">{p.payment_ref}</td>
                    <td className="py-2 pr-3 text-slate-300">{p.account_ref}</td>
                    <td className="py-2 pr-3">
                      <span
                        className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                          p.status === "settled"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : p.status === "reversed"
                              ? "bg-rose-500/15 text-rose-300"
                              : "bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {p.status}
                      </span>
                    </td>
                    <td className="py-2 pr-3 uppercase text-slate-400">{p.payment_method}</td>
                    <td className="py-2 text-right font-mono text-slate-200">{p.amount_inr}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* Real Structured Sandbox Logs */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
          <ScrollText className="h-4 w-4 text-indigo-400" />
          Recent Sandbox Application Logs ({logs.length})
        </h3>
        <div className="max-h-48 overflow-y-auto space-y-1 font-mono text-[11px]">
          {logs.map((entry, idx) => (
            <div key={idx} className="rounded bg-slate-950/70 px-2.5 py-1.5 text-slate-300">
              <span className="text-slate-500">{entry.timestamp}</span>{" "}
              <span className="text-indigo-300">[{entry.level}]</span>{" "}
              <span className="text-slate-200">{entry.event}</span>{" "}
              <span className="text-slate-400">{JSON.stringify(entry.details)}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
