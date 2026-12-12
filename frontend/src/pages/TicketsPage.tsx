import { useEffect, useState } from "react";
import { ArrowRight, RefreshCw, Ticket } from "lucide-react";
import { listEngineeringTickets } from "../services/productApi";
import type { EngineeringTicketData } from "../types/api";

interface TicketsPageProps {
  onOpenCase: (caseId: string) => void;
}

export function TicketsPage({ onOpenCase }: TicketsPageProps) {
  const [tickets, setTickets] = useState<EngineeringTicketData[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      setTickets(await listEngineeringTickets());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tickets");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">
            Actionable Engineering Tickets
          </h2>
          <p className="text-xs text-slate-400">
            Internal engineering tasks bound strictly to human-approved, conflict-free PRD versions.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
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
        <div className="grid gap-3 md:grid-cols-2">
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
                <span className="font-medium text-slate-300">Scope:</span> {t.scope}
              </p>
              <div>
                <p className="font-medium text-slate-300">Acceptance Criteria:</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-400">
                  {t.acceptance_criteria.map((ac, i) => (
                    <li key={i}>{ac}</li>
                  ))}
                </ul>
              </div>
              {t.dependencies.length > 0 && (
                <p className="text-slate-400">
                  <span className="font-medium text-slate-300">Dependencies:</span>{" "}
                  {t.dependencies.join(", ")}
                </p>
              )}
              <div className="flex items-center justify-between border-t border-slate-800 pt-2 text-[11px] text-slate-400">
                <span>
                  Owner queue: <span className="font-mono text-slate-300">{t.assigned_role}</span> •
                  PRD {t.prd_version_id.slice(0, 8)}
                </span>
                <button
                  type="button"
                  onClick={() => onOpenCase(t.case_id)}
                  className="inline-flex items-center gap-1 text-sky-300 hover:underline"
                >
                  Open Case <ArrowRight className="h-3 w-3" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
