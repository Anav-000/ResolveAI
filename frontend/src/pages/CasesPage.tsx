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
          <h2 className="text-lg font-semibold text-slate-900">Persisted Cases</h2>
          <p className="text-xs text-slate-500">
            Select any case to inspect saved investigation history, PRDs, evidence, and resume
            conversations.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Cases
        </button>
      </div>

      <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs sm:grid-cols-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search reference, title, or request..."
            className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="submitted">submitted</option>
          <option value="gathering_context">gathering_context</option>
          <option value="awaiting_user">awaiting_user</option>
          <option value="awaiting_human_review">awaiting_human_review</option>
          <option value="investigating">investigating</option>
          <option value="pr_created">pr_created</option>
          <option value="escalated">escalated</option>
          <option value="product_discovery">product_discovery</option>
          <option value="requirement_conflict">requirement_conflict</option>
          <option value="prd_approved">prd_approved</option>
          <option value="tickets_created">tickets_created</option>
          <option value="resolved">resolved</option>
          <option value="reopened">reopened</option>
        </select>

        <select
          aria-label="Filter by classification"
          value={classificationFilter}
          onChange={(e) => setClassificationFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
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
          className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700"
        >
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center rounded-xl border border-slate-200 bg-white p-8 text-xs text-slate-500">
          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
          Loading persisted cases...
        </div>
      ) : cases.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-xs text-slate-500">
          No persisted cases match the current filters.
        </div>
      ) : (
        <div className="space-y-2.5">
          {cases.map((c) => (
            <div
              key={c.id}
              className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs transition hover:border-slate-300 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-bold text-indigo-700">
                    {c.reference_code}
                  </span>
                  <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                    {c.current_classification}
                    {c.classification_provisional ? " (provisional)" : ""}
                  </span>
                  <span className="rounded border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700">
                    {c.status}
                  </span>
                  {c.visibility === "restricted" && (
                    <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800">
                      restricted
                    </span>
                  )}
                </div>
                <p className="truncate text-sm font-semibold text-slate-900">{c.title}</p>
                <p className="line-clamp-1 text-xs text-slate-500">{c.original_request}</p>
              </div>

              <button
                type="button"
                onClick={() => onOpenCase(c.id)}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-700"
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
