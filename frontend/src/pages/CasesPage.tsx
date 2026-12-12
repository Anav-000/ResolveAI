import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Loader2, RefreshCw, Search } from "lucide-react";
import { listCases } from "../services/casesApi";
import type { CaseSummary } from "../types/api";

interface CasesPageProps {
  onOpenCase: (caseId: string) => void;
}

export function CasesPage({ onOpenCase }: CasesPageProps) {
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [classificationFilter, setClassificationFilter] = useState<string>("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await listCases({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
        classification: classificationFilter || undefined,
      });
      setCases(rows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cases");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, classificationFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-100">Persisted Cases</h2>
          <p className="text-xs text-slate-400">
            Select any persisted case to inspect its classification, evidence, and resume its
            conversation.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Cases
        </button>
      </div>

      {/* Filters */}
      <div className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4 sm:grid-cols-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search reference, title, or request..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="submitted">submitted</option>
          <option value="gathering_context">gathering_context</option>
          <option value="awaiting_user">awaiting_user</option>
          <option value="classified">classified</option>
          <option value="ready_for_investigation">ready_for_investigation</option>
          <option value="ready_for_product_planning">ready_for_product_planning</option>
          <option value="awaiting_human_review">awaiting_human_review</option>
          <option value="resolved">resolved</option>
        </select>

        <select
          aria-label="Filter by classification"
          value={classificationFilter}
          onChange={(e) => setClassificationFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
        >
          <option value="">All Classifications</option>
          <option value="unclassified">unclassified</option>
          <option value="bug">bug</option>
          <option value="new_feature">new_feature</option>
          <option value="enhancement">enhancement</option>
          <option value="configuration_operational">configuration_operational</option>
          <option value="duplicate">duplicate</option>
        </select>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200"
        >
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-xs text-slate-400">
          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
          Loading persisted cases...
        </div>
      ) : cases.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center text-xs text-slate-400">
          No persisted cases match the current filters.
        </div>
      ) : (
        <div className="space-y-2.5">
          {cases.map((c) => (
            <div
              key={c.id}
              className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-indigo-300">
                    {c.reference_code}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200">
                    {c.current_classification}
                    {c.classification_provisional ? " (provisional)" : ""}
                  </span>
                  <span className="rounded border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 text-[11px] text-indigo-200">
                    {c.status}
                  </span>
                </div>
                <p className="truncate text-sm font-medium text-slate-100">{c.title}</p>
                <p className="line-clamp-1 text-xs text-slate-400">{c.original_request}</p>
              </div>

              <button
                type="button"
                onClick={() => onOpenCase(c.id)}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-500"
              >
                Open in Workspace
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
