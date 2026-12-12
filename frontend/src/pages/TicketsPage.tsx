import { useEffect, useState } from "react";
import { ArrowRight, RefreshCw, Ticket, UserCheck } from "lucide-react";
import {
  addTicketProgress,
  assignTicket,
  getTicketDetail,
  transitionTicketStatus,
} from "../services/governanceApi";
import { listEngineeringTickets, listTrustedActors } from "../services/productApi";
import type {
  AuthUser,
  EngineeringTicketData,
  TicketDetailData,
  TrustedActorProfile,
} from "../types/api";

interface TicketsPageProps {
  currentUser: AuthUser;
  onOpenCase: (caseId: string) => void;
}

export function TicketsPage({ currentUser, onOpenCase }: TicketsPageProps) {
  const [tickets, setTickets] = useState<EngineeringTicketData[]>([]);
  const [actors, setActors] = useState<TrustedActorProfile[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<TicketDetailData | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [loading, setLoading] = useState<boolean>(true);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [assigneeByTicket, setAssigneeByTicket] = useState<Record<string, string>>({});
  const [noteByTicket, setNoteByTicket] = useState<Record<string, string>>({});
  const [evidenceByTicket, setEvidenceByTicket] = useState<Record<string, string>>({});

  const canAssign = currentUser.permissions.includes("tickets:assign");
  const canUpdate = currentUser.permissions.includes("tickets:update");

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [tList, actorList] = await Promise.all([
        listEngineeringTickets(),
        listTrustedActors().catch(() => []),
      ]);
      setTickets(tList);
      setActors(actorList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tickets");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function handleAssign(ticketId: string) {
    const owner = assigneeByTicket[ticketId];
    if (!owner) return;
    setBusy(true);
    setError(null);
    try {
      await assignTicket(ticketId, { owner_identity: owner });
      await load();
      if (selectedDetail?.ticket_id === ticketId) {
        setSelectedDetail(await getTicketDetail(ticketId));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to assign ticket");
    } finally {
      setBusy(false);
    }
  }

  async function handleTransition(ticketId: string, status: string) {
    setBusy(true);
    setError(null);
    try {
      const note = noteByTicket[ticketId]?.trim();
      const ev = evidenceByTicket[ticketId]?.trim();
      await transitionTicketStatus(ticketId, {
        status,
        reason: note || `Moved to ${status} by ${currentUser.email}`,
        completion_evidence: ev || undefined,
        blocker_info:
          status === "blocked" ? note || "Awaiting dependency or clarification" : undefined,
      });
      await load();
      if (selectedDetail?.ticket_id === ticketId) {
        setSelectedDetail(await getTicketDetail(ticketId));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ticket transition failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddNote(ticketId: string) {
    const note = noteByTicket[ticketId]?.trim();
    if (!note) return;
    setBusy(true);
    setError(null);
    try {
      await addTicketProgress(ticketId, { note });
      setNoteByTicket((prev) => ({ ...prev, [ticketId]: "" }));
      await load();
      if (selectedDetail?.ticket_id === ticketId) {
        setSelectedDetail(await getTicketDetail(ticketId));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record progress");
    } finally {
      setBusy(false);
    }
  }

  const visibleTickets =
    statusFilter === "all" ? tickets : tickets.filter((t) => t.status === statusFilter);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">
            Engineering Tickets &amp; Ownership Lifecycle
          </h2>
          <p className="text-xs text-slate-500">
            Internal engineering tasks bound to approved PRDs with dependency and completion evidence
            gates.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            aria-label="Filter tickets by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
          >
            <option value="all">All Statuses ({tickets.length})</option>
            <option value="open">Open</option>
            <option value="assigned">Assigned</option>
            <option value="in_progress">In Progress</option>
            <option value="blocked">Blocked</option>
            <option value="in_review">In Review</option>
            <option value="completed">Completed</option>
          </select>
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700"
        >
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-xs text-slate-500">Loading engineering tickets...</p>
      ) : visibleTickets.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          No engineering tickets match this filter. Approve a PRD version first to unlock ticket
          generation.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {visibleTickets.map((t) => (
            <div
              key={t.id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs space-y-2.5 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 font-mono font-bold text-indigo-700">
                  <Ticket className="h-3.5 w-3.5" />
                  {t.ticket_key}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 uppercase font-semibold text-slate-700">
                  {t.priority} • {t.status}
                </span>
              </div>
              <h3 className="text-sm font-semibold text-slate-900">{t.title}</h3>
              <p className="text-slate-700">{t.description}</p>
              <div className="grid gap-1 text-[11px] text-slate-600 sm:grid-cols-2">
                <p>
                  <span className="font-semibold text-slate-800">Owner:</span>{" "}
                  {t.owner_identity ?? "Unassigned"}
                </p>
                <p>
                  <span className="font-semibold text-slate-800">PRD Ref:</span>{" "}
                  <span className="font-mono">{t.prd_version_id.slice(0, 8)}</span>
                </p>
                <p>
                  <span className="font-semibold text-slate-800">Scope:</span> {t.scope}
                </p>
                {t.due_at && (
                  <p>
                    <span className="font-semibold text-slate-800">Due:</span>{" "}
                    {new Date(t.due_at).toLocaleDateString()}
                  </p>
                )}
              </div>

              {t.dependencies.length > 0 && (
                <p className="text-[11px] text-slate-600">
                  <span className="font-semibold text-slate-800">Dependencies:</span>{" "}
                  {t.dependencies.join(", ")}
                </p>
              )}

              {t.blocker_info && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 p-2 text-rose-800">
                  Blocker: {t.blocker_info}
                </div>
              )}

              {t.completion_evidence && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-2 text-emerald-800">
                  Completion Evidence: {t.completion_evidence}
                </div>
              )}

              <div>
                <p className="font-semibold text-slate-800">Acceptance Criteria:</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-600">
                  {t.acceptance_criteria.map((ac, i) => (
                    <li key={i}>{ac}</li>
                  ))}
                </ul>
              </div>

              {t.progress_notes && t.progress_notes.length > 0 && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-2 space-y-1">
                  <p className="font-semibold text-slate-700">Latest Progress:</p>
                  {t.progress_notes.slice(-2).map((pn, i) => (
                    <p key={i} className="text-[11px] text-slate-600">
                      [{pn.author_identity}] {pn.note}
                    </p>
                  ))}
                </div>
              )}

              {canAssign && actors.length > 0 && (
                <div className="flex items-center gap-2 pt-1">
                  <select
                    aria-label={`Assign ${t.ticket_key}`}
                    value={assigneeByTicket[t.id] ?? t.owner_identity ?? ""}
                    onChange={(e) =>
                      setAssigneeByTicket((prev) => ({ ...prev, [t.id]: e.target.value }))
                    }
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-2 py-1 text-slate-800"
                  >
                    <option value="">Select internal owner...</option>
                    {actors.map((a) => (
                      <option key={a.identity} value={a.identity}>
                        {a.display_name} ({a.role})
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={busy || !(assigneeByTicket[t.id] ?? "")}
                    onClick={() => void handleAssign(t.id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1 text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <UserCheck className="h-3 w-3" /> Assign
                  </button>
                </div>
              )}

              {canUpdate && (
                <div className="space-y-1.5 border-t border-slate-100 pt-2">
                  <input
                    type="text"
                    value={noteByTicket[t.id] ?? ""}
                    onChange={(e) =>
                      setNoteByTicket((prev) => ({ ...prev, [t.id]: e.target.value }))
                    }
                    placeholder="Progress note / transition reason / blocker detail..."
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-slate-900"
                  />
                  <input
                    type="text"
                    value={evidenceByTicket[t.id] ?? ""}
                    onChange={(e) =>
                      setEvidenceByTicket((prev) => ({ ...prev, [t.id]: e.target.value }))
                    }
                    placeholder="Completion evidence (required to mark completed)..."
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-slate-900"
                  />
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleAddNote(t.id)}
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700 hover:bg-slate-100"
                    >
                      Save Note
                    </button>
                    {["in_progress", "blocked", "in_review", "completed"].map((st) => (
                      <button
                        key={st}
                        type="button"
                        disabled={busy}
                        onClick={() => void handleTransition(t.id, st)}
                        className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 font-medium text-indigo-700 hover:bg-indigo-100"
                      >
                        → {st}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="flex items-center justify-between border-t border-slate-100 pt-2 text-[11px] text-slate-500">
                <button
                  type="button"
                  onClick={() => void getTicketDetail(t.id).then(setSelectedDetail)}
                  className="font-medium text-slate-700 hover:underline"
                >
                  Inspect History
                </button>
                <button
                  type="button"
                  onClick={() => onOpenCase(t.case_id)}
                  className="inline-flex items-center gap-1 font-medium text-indigo-700 hover:text-indigo-900"
                >
                  Open Case <ArrowRight className="h-3 w-3" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {selectedDetail && (
        <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs text-xs space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-slate-900">
              {selectedDetail.ticket_key} Lifecycle History
            </h3>
            <button
              type="button"
              onClick={() => setSelectedDetail(null)}
              className="text-slate-500 hover:text-slate-900"
            >
              Close
            </button>
          </div>
          <div className="space-y-1.5">
            {selectedDetail.history.map((h) => (
              <div
                key={h.id}
                className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-slate-700"
              >
                <span className="font-mono font-semibold text-indigo-700">
                  {h.from_status ?? "created"} → {h.to_status}
                </span>{" "}
                by {h.changed_by_identity} — {h.reason ?? "No reason"}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
