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
          <h2 className="text-lg font-semibold text-slate-900">
            Product Requirements &amp; Immutable PRD Versions
          </h2>
          <p className="text-xs text-slate-500">
            Review versioned PRDs, agreed decisions, baselines vs proposed metrics, and open cases.
          </p>
        </div>
        <button
          type="button"
          onClick={loadAll}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-xs text-slate-500">Loading product requirements...</p>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          No PRDs generated yet. Start product discovery on a new feature or enhancement case in AI
          Workspace.
        </div>
      ) : (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="space-y-2.5 lg:col-span-4">
            {items.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => void selectRequirement(item.case_id)}
                className={`w-full rounded-xl border p-3.5 text-left shadow-xs transition ${
                  selectedDetail?.id === item.id
                    ? "border-indigo-400 bg-indigo-50/40"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-mono font-bold text-indigo-700">
                    {item.case_reference_code}
                  </span>
                  <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-medium text-slate-700">
                    v{item.current_version_number} • {item.latest_approval_status ?? item.status}
                  </span>
                </div>
                <p className="mt-1.5 text-sm font-semibold text-slate-900">{item.title}</p>
                <div className="mt-1.5 flex items-center gap-3 text-[11px] text-slate-500">
                  <span>Conflicts: {item.unresolved_conflicts_count}</span>
                  <span>Tickets: {item.tickets_count}</span>
                </div>
              </button>
            ))}
          </div>

          <div className="lg:col-span-8">
            {selectedDetail && (
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div>
                    <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
                      <FileText className="h-4 w-4 text-indigo-600" />
                      {selectedDetail.title}
                    </h3>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {selectedDetail.business_objective}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onOpenCase(selectedDetail.case_id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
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
                        className={`rounded-lg px-2.5 py-1 text-xs font-mono transition ${
                          activeVersion?.id === v.id
                            ? "bg-indigo-600 text-white"
                            : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                        }`}
                      >
                        v{v.version_number} ({v.approval_status})
                      </button>
                    ))}
                  </div>
                )}

                {activeVersion ? (
                  <div className="space-y-3 text-xs">
                    <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
                      <p className="font-semibold text-slate-900">Executive Summary</p>
                      <p className="mt-1 leading-relaxed text-slate-700">
                        {activeVersion.content.executive_summary}
                      </p>
                    </div>
                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 space-y-1.5">
                        <p className="font-semibold text-slate-900">
                          Business Problem, Goals &amp; Solution
                        </p>
                        <p className="text-slate-700">{activeVersion.content.business_problem}</p>
                        <p className="text-slate-600">
                          <span className="font-semibold text-slate-800">Proposed:</span>{" "}
                          {activeVersion.content.proposed_solution}
                        </p>
                        <p className="text-slate-600">
                          <span className="font-semibold text-slate-800">Goals:</span>{" "}
                          {activeVersion.content.goals.join(" • ")}
                        </p>
                        <p className="text-slate-600">
                          <span className="font-semibold text-slate-800">Non-Goals:</span>{" "}
                          {activeVersion.content.non_goals.join(" • ")}
                        </p>
                      </div>

                      <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 space-y-1.5">
                        <p className="font-semibold text-slate-900">Functional Requirements</p>
                        <ul className="list-disc space-y-1 pl-4 text-slate-700">
                          {activeVersion.content.functional_requirements.map((r, i) => (
                            <li key={i}>{r}</li>
                          ))}
                        </ul>
                      </div>

                      <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 space-y-1.5">
                        <p className="font-semibold text-slate-900">Acceptance Criteria</p>
                        <ul className="space-y-1 text-slate-700">
                          {activeVersion.content.acceptance_criteria.map((ac) => (
                            <li key={ac.id}>
                              <span className="font-mono font-semibold text-indigo-700">
                                {ac.id}:
                              </span>{" "}
                              {ac.criterion}
                            </li>
                          ))}
                        </ul>
                      </div>

                      <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 space-y-1.5">
                        <p className="font-semibold text-slate-900">
                          Baselines, Targets &amp; Open Questions
                        </p>
                        {activeVersion.content.baseline_metrics.map((m, i) => (
                          <p key={`b-${i}`} className="text-slate-600">
                            Baseline ({m.source_type}): {m.name} = {m.value_or_target}
                          </p>
                        ))}
                        {activeVersion.content.success_metrics.map((m, i) => (
                          <p key={`s-${i}`} className="text-emerald-700">
                            Target ({m.source_type}): {m.name} = {m.value_or_target}
                          </p>
                        ))}
                        {activeVersion.content.open_questions.length > 0 && (
                          <p className="text-amber-800">
                            Open Questions: {activeVersion.content.open_questions.join("; ")}
                          </p>
                        )}
                      </div>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">
                    Discovery in progress — no PRD version drafted yet.
                  </p>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
