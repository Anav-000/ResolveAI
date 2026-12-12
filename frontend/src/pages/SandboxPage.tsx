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
import type { AuthUser } from "../types/api";

interface SandboxPageProps {
  currentUser: AuthUser;
}

export function SandboxPage({ currentUser }: SandboxPageProps) {
  const [health, setHealth] = useState<SandboxHealth | null>(null);
  const [dashboard, setDashboard] = useState<SandboxDashboardSummary | null>(null);
  const [payments, setPayments] = useState<SandboxPaymentItem[]>([]);
  const [logs, setLogs] = useState<SandboxLogEntry[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>("2026-12-11");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [agentRole, setAgentRole] = useState<string>("agent");
  const [timezoneName, setTimezoneName] = useState<string>("Asia/Kolkata");
  const [localTimeIso, setLocalTimeIso] = useState<string>("2026-12-11T19:05:00+05:30");
  const [callingResult, setCallingResult] = useState<SandboxCallingResult | null>(null);

  const canReset = currentUser.permissions.includes("sandbox:reset");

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
    if (!canReset) return;
    if (
      typeof window !== "undefined" &&
      typeof window.confirm === "function" &&
      !window.confirm("Reset synthetic collection sandbox fixtures back to baseline?")
    ) {
      return;
    }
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
      <div className="flex flex-col gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-amber-800">
            Intentionally Defective Baseline — Synthetic Demonstration Data Only
          </p>
          <p className="mt-0.5 text-xs text-amber-900/90">
            Isolated from ResolveAI platform DB &amp; production. Bug A intentionally counts
            reversed ACH payments on the baseline app so per-case workspaces can reproduce and fix
            it safely.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void loadAll()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          {canReset && (
            <button
              type="button"
              onClick={() => void handleReset()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-xs font-medium text-amber-900 hover:bg-amber-100"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Sandbox Fixtures
            </button>
          )}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-600" />
          {error}
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs flex flex-wrap items-center justify-between gap-4 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          <span className="flex items-center gap-1.5 font-medium text-slate-800">
            <Database className="h-4 w-4 text-indigo-600" />
            Sandbox Health:{" "}
            <span className="font-semibold text-emerald-700">
              {health?.status ?? "checking..."}
            </span>
          </span>
          <span className="text-slate-600">
            Calling Policy:{" "}
            <span className="font-mono font-semibold text-slate-900">
              {health?.calling_window ?? "08:00-19:00"} ({health?.timezone ?? "Asia/Kolkata"})
            </span>
          </span>
          <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-600">
            Eval Fault Injection Baseline:{" "}
            {health?.fault_injection_enabled ? "ON" : "OFF (Safe Default)"}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="sb-date" className="text-slate-600">
            Reporting Date:
          </label>
          <select
            id="sb-date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-slate-900"
          >
            <option value="2026-12-11">2026-12-11 (Bug A Demo Day)</option>
            <option value="2026-12-10">2026-12-10</option>
          </select>
        </div>
      </section>

      {dashboard && (
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs font-medium text-slate-500">
              Daily Collected (Defective Baseline)
            </p>
            <p className="mt-1 text-xl font-bold font-mono text-slate-900">
              INR {dashboard.daily_collected_inr}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              Count: {dashboard.successful_payment_count} payments
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs font-medium text-slate-500">Reversed Payments</p>
            <p className="mt-1 text-xl font-bold font-mono text-rose-700">
              INR {dashboard.reversed_payment_inr}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              Count: {dashboard.reversed_payment_count} ACH reversals
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs font-medium text-slate-500">Pending Clearing</p>
            <p className="mt-1 text-xl font-bold font-mono text-amber-700">
              INR {dashboard.pending_payment_inr}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              Count: {dashboard.pending_payment_count} pending
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs font-medium text-slate-500">Refunded</p>
            <p className="mt-1 text-xl font-bold font-mono text-slate-800">
              INR {dashboard.refunded_payment_inr}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              Delinquent Base: INR {dashboard.total_delinquent_principal_inr}
            </p>
          </div>
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs space-y-3 lg:col-span-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <PhoneCall className="h-4 w-4 text-indigo-600" />
            Outbound Calling Policy Checker
          </h3>
          <p className="text-xs text-slate-500">
            Tests fictional org policy allowing outbound collection calls strictly between 08:00
            and 19:00 (7:00 PM) local customer time.
          </p>

          <form onSubmit={(e) => void handleCallingCheck(e)} className="space-y-3 text-xs">
            <div>
              <label htmlFor="call-role" className="block font-medium text-slate-700">
                Caller Role
              </label>
              <select
                id="call-role"
                value={agentRole}
                onChange={(e) => setAgentRole(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              >
                <option value="agent">agent</option>
                <option value="senior_agent">senior_agent</option>
                <option value="supervisor">supervisor</option>
                <option value="viewer">viewer (ineligible)</option>
              </select>
            </div>
            <div>
              <label htmlFor="call-tz" className="block font-medium text-slate-700">
                Customer Timezone
              </label>
              <input
                id="call-tz"
                type="text"
                value={timezoneName}
                onChange={(e) => setTimezoneName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="call-time" className="block font-medium text-slate-700">
                Local Time (ISO-8601)
              </label>
              <input
                id="call-time"
                type="text"
                value={localTimeIso}
                onChange={(e) => setLocalTimeIso(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-slate-900"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-700"
            >
              Check Calling Eligibility
            </button>
          </form>

          {callingResult && (
            <div
              className={`rounded-lg border p-3 text-xs ${
                callingResult.allowed
                  ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                  : "border-rose-200 bg-rose-50 text-rose-900"
              }`}
            >
              <p className="flex items-center gap-1.5 font-semibold">
                {callingResult.allowed ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <XCircle className="h-4 w-4 text-rose-600" />
                )}
                {callingResult.reason_code}
              </p>
              <p className="mt-1">{callingResult.message}</p>
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs space-y-3 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              Synthetic Payment Ledger ({payments.length})
            </h3>
            <select
              aria-label="Filter payments by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-900"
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
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="py-2 px-2">Ref</th>
                  <th className="py-2 px-2">Account</th>
                  <th className="py-2 px-2">Status</th>
                  <th className="py-2 px-2">Method</th>
                  <th className="py-2 px-2 text-right">Amount (INR)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {payments.map((p) => (
                  <tr key={p.payment_id} className="hover:bg-slate-50/70">
                    <td className="py-2 px-2 font-mono text-slate-800">{p.payment_ref}</td>
                    <td className="py-2 px-2 text-slate-700">{p.account_ref}</td>
                    <td className="py-2 px-2">
                      <span
                        className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                          p.status === "settled"
                            ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                            : p.status === "reversed"
                              ? "border-rose-200 bg-rose-50 text-rose-700"
                              : "border-amber-200 bg-amber-50 text-amber-800"
                        }`}
                      >
                        {p.status}
                      </span>
                    </td>
                    <td className="py-2 px-2 uppercase text-slate-500">{p.payment_method}</td>
                    <td className="py-2 px-2 text-right font-mono font-semibold text-slate-900">
                      {p.amount_inr}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs space-y-2">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <ScrollText className="h-4 w-4 text-indigo-600" />
          Recent Sandbox Application Logs ({logs.length})
        </h3>
        <div className="max-h-48 overflow-y-auto space-y-1 font-mono text-[11px]">
          {logs.map((entry, idx) => (
            <div
              key={idx}
              className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-700"
            >
              <span className="text-slate-400">{entry.timestamp}</span>{" "}
              <span className="font-semibold text-indigo-700">[{entry.level}]</span>{" "}
              <span className="font-semibold text-slate-900">{entry.event}</span>{" "}
              <span className="text-slate-600">{JSON.stringify(entry.details)}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
