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
        blocker_info: status === "blocked" ? note || "Awaiting dependency or clarification" : undefined,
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

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">
            Engineering Tickets &amp; Ownership Lifecycle
          </h2>
          <p className="text-xs text-slate-400">
            Internal engineering tasks bound to approved PRDs with dependency and completion evidence gates.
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

      {loading ? (
        <p className="text-xs text-slate-400">Loading engineering tickets...</p>
      ) : tickets.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-center text-sm text-slate-400">
          No engineering tickets generated yet. Approve a PRD version first to unlock ticket generation.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {tickets.map((t) => (
            <div
              key={t.id}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2.5 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 font-mono font-semibold text-indigo-300">
                  <Ticket className="h-3.5 w-3.5" />
                  {t.ticket_key}
                </span>
                <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-slate-200">
                  {t.priority} • {t.status}
                </span>
              </div>
              <h3 className="text-sm font-semibold text-slate-100">{t.title}</h3>
              <p className="text-slate-300">{t.description}</p>
              <p className="text-slate-400">
                <span className="font-medium text-slate-300">Owner:</span>{" "}
                {t.owner_identity ?? "Unassigned"} •{" "}
                <span className="font-medium text-slate-300">Scope:</span> {t.scope}
              </p>

              {t.blocker_info && (
                <div className="rounded border border-rose-500/30 bg-rose-950/20 p-2 text-rose-200">
                  Blocker: {t.blocker_info}
                </div>
              )}

              <div>
                <p className="font-medium text-slate-300">Acceptance Criteria:</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-400">
                  {t.acceptance_criteria.map((ac, i) => (
                    <li key={i}>{ac}</li>
                  ))}
                </ul>
              </div>

              {t.progress_notes && t.progress_notes.length > 0 && (
                <div className="rounded border border-slate-800 bg-slate-950/50 p-2 space-y-1">
                  <p className="font-medium text-slate-300">Latest Progress:</p>
                  {t.progress_notes.slice(-2).map((pn, i) => (
                    <p key={i} className="text-[11px] text-slate-400">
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
                    className="flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-slate-200"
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
                    className="inline-flex items-center gap-1 rounded bg-indigo-600 px-2.5 py-1 text-white hover:bg-indigo-500 disabled:opacity-50"
                  >
                    <UserCheck className="h-3 w-3" /> Assign
                  </button>
                </div>
              )}

              {canUpdate && (
                <div className="space-y-1.5 border-t border-slate-800 pt-2">
                  <input
                    type="text"
                    value={noteByTicket[t.id] ?? ""}
                    onChange={(e) =>
                      setNoteByTicket((prev) => ({ ...prev, [t.id]: e.target.value }))
                    }
                    placeholder="Progress note / transition reason / blocker detail..."
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-slate-100"
                  />
                  <input
                    type="text"
                    value={evidenceByTicket[t.id] ?? ""}
                    onChange={(e) =>
                      setEvidenceByTicket((prev) => ({ ...prev, [t.id]: e.target.value }))
                    }
                    placeholder="Completion evidence (required to mark completed)..."
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-slate-100"
                  />
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleAddNote(t.id)}
                      className="rounded border border-slate-700 bg-slate-800 px-2 py-1 text-slate-200 hover:bg-slate-700"
                    >
                      Save Note
                    </button>
                    {["in_progress", "blocked", "in_review", "completed"].map((st) => (
                      <button
                        key={st}
                        type="button"
                        disabled={busy}
                        onClick={() => void handleTransition(t.id, st)}
                        className="rounded border border-indigo-500/30 bg-indigo-500/10 px-2 py-1 text-indigo-200 hover:bg-indigo-500/20"
                      >
                        → {st}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="flex items-center justify-between border-t border-slate-800 pt-2 text-[11px] text-slate-400">
                <button
                  type="button"
                  onClick={() => void getTicketDetail(t.id).then(setSelectedDetail)}
                  className="text-slate-300 hover:underline"
                >
                  Inspect History
                </button>
                <button
                  type="button"
                  onClick={() => onOpenCase(t.case_id)}
                  className="inline-flex items-center gap-1 font-medium text-indigo-300 hover:text-indigo-200"
                >
                  Open Case <ArrowRight className="h-3 w-3" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {selectedDetail && (
        <section className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 text-xs space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-slate-100">
              {selectedDetail.ticket_key} Lifecycle History
            </h3>
            <button
              type="button"
              onClick={() => setSelectedDetail(null)}
              className="text-slate-400 hover:text-slate-200"
            >
              Close
            </button>
          </div>
          <div className="space-y-1.5">
            {selectedDetail.history.map((h) => (
              <div key={h.id} className="rounded bg-slate-950/70 px-3 py-1.5 text-slate-300">
                <span className="font-mono text-indigo-300">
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
