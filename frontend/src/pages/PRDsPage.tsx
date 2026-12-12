import { useEffect, useState } from "react";
import { ArrowRight, FileText, GitBranch, RefreshCw } from "lucide-react";
import { getCaseProductDetail, listPRDs } from "../services/productApi";
import type {
  ProductRequirementDetailData,
  ProductRequirementListItem,
} from "../types/api";

interface PRDsPageProps {
  onOpenCase: (caseId: string) => void;
}

export function PRDsPage({ onOpenCase }: PRDsPageProps) {
  const [items, setItems] = useState<ProductRequirementListItem[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<ProductRequirementDetailData | null>(null);
  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const list = await listPRDs();
      setItems(list);
      if (list.length > 0 && !selectedDetail) {
        const detail = await getCaseProductDetail(list[0].case_id);
        setSelectedDetail(detail);
        setSelectedVersionId(detail?.current_version_id ?? null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load PRDs");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function selectRequirement(caseId: string) {
    setError(null);
    try {
      const detail = await getCaseProductDetail(caseId);
      setSelectedDetail(detail);
      setSelectedVersionId(detail?.current_version_id ?? detail?.prd_versions[0]?.id ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load PRD versions");
    }
  }

  const activeVersion =
    selectedDetail?.prd_versions.find((v) => v.id === selectedVersionId) ??
    selectedDetail?.prd_versions[0] ??
    null;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">
            Product Requirements & Immutable PRD Versions
          </h2>
          <p className="text-xs text-slate-400">
            Review versioned PRDs, agreed decisions, baselines vs proposed metrics, and open cases.
          </p>
        </div>
        <button
          type="button"
          onClick={loadAll}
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
        <p className="text-xs text-slate-400">Loading product requirements...</p>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-center text-sm text-slate-400">
          No PRDs generated yet. Start product discovery on a new feature or enhancement case in AI Workspace.
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="space-y-2 lg:col-span-4">
            {items.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => selectRequirement(item.case_id)}
                className={`w-full rounded-xl border p-3 text-left transition ${
                  selectedDetail?.id === item.id
                    ? "border-sky-500/60 bg-slate-900"
                    : "border-slate-800 bg-slate-900/50 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-mono text-sky-300">{item.case_reference_code}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-300">
                    v{item.current_version_number} • {item.latest_approval_status ?? item.status}
                  </span>
                </div>
                <p className="mt-1 text-sm font-medium text-slate-100">{item.title}</p>
                <div className="mt-1.5 flex items-center gap-3 text-[11px] text-slate-400">
                  <span>Conflicts: {item.unresolved_conflicts_count}</span>
                  <span>Tickets: {item.tickets_count}</span>
                </div>
              </button>
            ))}
          </div>

          <div className="lg:col-span-8">
            {selectedDetail && (
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                  <div>
                    <h3 className="flex items-center gap-2 text-base font-semibold text-slate-100">
                      <FileText className="h-4 w-4 text-sky-400" />
                      {selectedDetail.title}
                    </h3>
                    <p className="text-xs text-slate-400">{selectedDetail.business_objective}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onOpenCase(selectedDetail.case_id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
                  >
                    Open in Workspace
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>

                {selectedDetail.prd_versions.length > 0 && (
                  <div className="flex flex-wrap items-center gap-2">
                    <GitBranch className="h-3.5 w-3.5 text-slate-400" />
                    {selectedDetail.prd_versions.map((v) => (
                      <button
                        key={v.id}
                        type="button"
                        onClick={() => setSelectedVersionId(v.id)}
                        className={`rounded px-2.5 py-1 text-xs font-mono ${
                          activeVersion?.id === v.id
                            ? "bg-sky-600 text-white"
                            : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        v{v.version_number} ({v.approval_status})
                      </button>
                    ))}
                  </div>
                )}

                {activeVersion ? (
                  <div className="space-y-3 text-xs">
                    <div className="rounded border border-slate-800 bg-slate-950/60 p-3">
                      <p className="font-semibold text-slate-200">Executive Summary</p>
                      <p className="mt-1 text-slate-300">{activeVersion.content.executive_summary}</p>
                    </div>
                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="rounded border border-slate-800 bg-slate-950/60 p-3">
                        <p className="font-semibold text-slate-200">Functional Requirements</p>
                        <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-300">
                          {activeVersion.content.functional_requirements.map((r, i) => (
                            <li key={i}>{r}</li>
                          ))}
                        </ul>
                      </div>
                      <div className="rounded border border-slate-800 bg-slate-950/60 p-3">
                        <p className="font-semibold text-slate-200">Acceptance Criteria</p>
                        <ul className="mt-1 space-y-1 text-slate-300">
                          {activeVersion.content.acceptance_criteria.map((ac) => (
                            <li key={ac.id}>
                              <span className="font-mono text-sky-300">{ac.id}:</span> {ac.criterion}
                            </li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-slate-400">Discovery in progress — no PRD version drafted yet.</p>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
