import { useEffect, useState } from "react";
import { ArrowRight, Bell, Check, Clock, Play, RefreshCw } from "lucide-react";
import {
  acknowledgeFollowUp,
  evaluateFollowUps,
  listFollowUps,
  listNotifications,
  markNotificationRead,
  resolveFollowUp,
} from "../services/governanceApi";
import type {
  AuthUser,
  FollowUpEvaluationResult,
  FollowUpItem,
  InAppNotificationItem,
} from "../types/api";

interface FollowUpsPageProps {
  currentUser: AuthUser;
  onOpenCase: (caseId: string) => void;
}

export function FollowUpsPage({ currentUser, onOpenCase }: FollowUpsPageProps) {
  const [followUps, setFollowUps] = useState<FollowUpItem[]>([]);
  const [notifications, setNotifications] = useState<InAppNotificationItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [lastEval, setLastEval] = useState<FollowUpEvaluationResult | null>(null);
  const [filterStatus, setFilterStatus] = useState<string>("all");

  const canEvaluate = currentUser.permissions.includes("followups:evaluate");

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [fuRows, notifRows] = await Promise.all([
        listFollowUps(filterStatus !== "all" ? { status: filterStatus } : undefined),
        listNotifications(canEvaluate),
      ]);
      setFollowUps(fuRows);
      setNotifications(notifRows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load follow-ups");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterStatus]);

  async function handleEvaluateNow() {
    setBusy(true);
    setError(null);
    try {
      const res = await evaluateFollowUps();
      setLastEval(res);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to evaluate follow-ups");
    } finally {
      setBusy(false);
    }
  }

  async function handleAcknowledge(id: string) {
    setBusy(true);
    setError(null);
    try {
      await acknowledgeFollowUp(id, `Acknowledged by ${currentUser.email}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to acknowledge follow-up");
    } finally {
      setBusy(false);
    }
  }

  async function handleResolve(id: string) {
    setBusy(true);
    setError(null);
    try {
      await resolveFollowUp(id, `Resolved by ${currentUser.email}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve follow-up");
    } finally {
      setBusy(false);
    }
  }

  async function handleMarkRead(id: string) {
    try {
      await markNotificationRead(id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to mark notification read");
    }
  }

  const nowMs = Date.now();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">
            Autonomous Follow-ups &amp; In-App Inbox
          </h2>
          <p className="text-xs text-slate-400">
            Tracked stakeholder actions, overdue reminders, bounded escalations, and notification history.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter follow-up status"
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200"
          >
            <option value="all">All Statuses</option>
            <option value="pending">Pending</option>
            <option value="reminded">Reminded</option>
            <option value="escalated">Escalated</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="resolved">Resolved</option>
          </select>
          {canEvaluate && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleEvaluateNow()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              Evaluate Due Follow-ups
            </button>
          )}
          <button
            type="button"
            disabled={busy || loading}
            onClick={() => void load()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {lastEval && (
        <div className="rounded-lg border border-indigo-500/30 bg-indigo-950/20 p-3 text-xs text-indigo-200">
          Scheduler check: checked {lastEval.due_checked} due item(s), created{" "}
          {lastEval.notifications_created} notification(s), escalated {lastEval.escalated_count}.
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="space-y-3 lg:col-span-2">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-200">
            <Clock className="h-4 w-4 text-amber-400" />
            Follow-up Queue ({followUps.length})
          </h3>
          {loading ? (
            <p className="text-xs text-slate-400">Loading follow-ups...</p>
          ) : followUps.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-center text-xs text-slate-400">
              No follow-up reminders match the selected filter.
            </div>
          ) : (
            <div className="space-y-3">
              {followUps.map((f) => {
                const isOverdue =
                  f.status !== "resolved" && new Date(f.due_at).getTime() <= nowMs;
                const canAck =
                  f.responsible_identity === currentUser.email ||
                  currentUser.permissions.includes("followups:evaluate");
                return (
                  <div
                    key={f.id}
                    className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-indigo-300">
                        {f.follow_up_type} • Owner: {f.responsible_identity}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {isOverdue && (
                          <span className="rounded bg-rose-500/15 px-2 py-0.5 text-[10px] font-medium text-rose-300">
                            OVERDUE
                          </span>
                        )}
                        <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-slate-200">
                          {f.status} ({f.reminder_count}/{f.escalation_threshold})
                        </span>
                      </div>
                    </div>
                    <p className="text-slate-200">{f.reason}</p>
                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-2 text-[11px] text-slate-400">
                      <span>Due: {new Date(f.due_at).toLocaleString()}</span>
                      <div className="flex items-center gap-2">
                        {f.case_id && (
                          <button
                            type="button"
                            onClick={() => onOpenCase(f.case_id!)}
                            className="inline-flex items-center gap-1 text-indigo-300 hover:text-indigo-200"
                          >
                            Open Case <ArrowRight className="h-3 w-3" />
                          </button>
                        )}
                        {f.status !== "resolved" && canAck && (
                          <>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => void handleAcknowledge(f.id)}
                              className="rounded border border-slate-700 bg-slate-800 px-2 py-1 text-slate-200 hover:bg-slate-700"
                            >
                              Acknowledge
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => void handleResolve(f.id)}
                              className="inline-flex items-center gap-1 rounded bg-emerald-600/80 px-2 py-1 text-white hover:bg-emerald-500"
                            >
                              <Check className="h-3 w-3" />
                              Resolve
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <section className="space-y-3">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-200">
            <Bell className="h-4 w-4 text-indigo-400" />
            In-App Notifications ({notifications.filter((n) => !n.is_read).length} unread)
          </h3>
          <div className="space-y-2 max-h-[36rem] overflow-y-auto pr-1">
            {notifications.length === 0 ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs text-slate-400">
                No reminders have fired yet.
              </div>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className={`rounded-lg border p-3 text-xs space-y-1 ${
                    n.is_read
                      ? "border-slate-800 bg-slate-900/40 text-slate-400"
                      : "border-indigo-500/40 bg-indigo-950/20 text-slate-200"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold">{n.title}</span>
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase">
                      {n.severity}
                    </span>
                  </div>
                  <p>{n.message}</p>
                  <div className="flex items-center justify-between pt-1 text-[10px] text-slate-400">
                    <span>To: {n.recipient_identity}</span>
                    {!n.is_read && (
                      <button
                        type="button"
                        onClick={() => void handleMarkRead(n.id)}
                        className="text-indigo-300 hover:underline"
                      >
                        Mark read
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
