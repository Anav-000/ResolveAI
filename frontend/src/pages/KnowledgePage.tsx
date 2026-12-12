import { FormEvent, useEffect, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  History,
  Plus,
  RefreshCw,
  Search,
} from "lucide-react";
import {
  approveKnowledgeVersion,
  createKnowledgeRecord,
  flagKnowledgeContradiction,
  getKnowledgeDetail,
  listAllKnowledge,
  proposeKnowledgeVersion,
  resolveKnowledgeContradiction,
} from "../services/governanceApi";
import type { AuthUser, KnowledgeDetailData, KnowledgeRecordItem } from "../types/api";

interface KnowledgePageProps {
  currentUser: AuthUser;
}

export function KnowledgePage({ currentUser }: KnowledgePageProps) {
  const [records, setRecords] = useState<KnowledgeRecordItem[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<KnowledgeDetailData | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [newTitle, setNewTitle] = useState<string>("");
  const [newCategory, setNewCategory] = useState<string>("business_policy");
  const [newContent, setNewContent] = useState<string>("");
  const [newProvenance, setNewProvenance] = useState<string>("");

  const [updateContent, setUpdateContent] = useState<string>("");
  const [updateReason, setUpdateReason] = useState<string>("");
  const [flagNotes, setFlagNotes] = useState<string>("");
  const [resolveNotes, setResolveNotes] = useState<string>("");

  const canPropose = currentUser.permissions.includes("knowledge:propose");
  const canApprove = currentUser.permissions.includes("knowledge:approve");

  async function load(q?: string) {
    setLoading(true);
    setError(null);
    try {
      setRecords(await listAllKnowledge(q ?? searchQuery, true));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load knowledge");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function selectRecord(id: string) {
    setError(null);
    try {
      const detail = await getKnowledgeDetail(id);
      setSelectedDetail(detail);
      setUpdateContent(detail.record.content);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load record versions");
    }
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const created = await createKnowledgeRecord({
        title: newTitle,
        category: newCategory,
        content: newContent,
        source_provenance: newProvenance || `manual:${currentUser.email}`,
        tags: [newCategory],
      });
      setNewTitle("");
      setNewContent("");
      setNewProvenance("");
      await load();
      await selectRecord(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create knowledge");
    } finally {
      setBusy(false);
    }
  }

  async function handleProposeVersion(e: FormEvent) {
    e.preventDefault();
    if (!selectedDetail) return;
    setBusy(true);
    setError(null);
    try {
      await proposeKnowledgeVersion(selectedDetail.record.id, {
        content: updateContent,
        source_provenance: `user_proposal:${currentUser.email}`,
        change_reason: updateReason,
      });
      setUpdateReason("");
      await load();
      await selectRecord(selectedDetail.record.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to propose version");
    } finally {
      setBusy(false);
    }
  }

  async function handleFlagDispute() {
    if (!selectedDetail || !flagNotes.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await flagKnowledgeContradiction(selectedDetail.record.id, {
        conflict_notes: flagNotes,
        conflicting_source: currentUser.email,
      });
      setFlagNotes("");
      await load();
      await selectRecord(selectedDetail.record.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to flag contradiction");
    } finally {
      setBusy(false);
    }
  }

  async function handleResolveDispute(decision: "approve_current" | "mark_outdated") {
    if (!selectedDetail) return;
    setBusy(true);
    setError(null);
    try {
      await resolveKnowledgeContradiction(selectedDetail.record.id, {
        decision,
        resolution_notes:
          resolveNotes.trim() || `Resolved (${decision}) by ${currentUser.email}`,
      });
      setResolveNotes("");
      await load();
      await selectRecord(selectedDetail.record.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve knowledge");
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveVersion(versionId: string) {
    if (!selectedDetail) return;
    setBusy(true);
    setError(null);
    try {
      await approveKnowledgeVersion(
        selectedDetail.record.id,
        versionId,
        `Activated by ${currentUser.email}`
      );
      await load();
      await selectRecord(selectedDetail.record.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to approve version");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">
            Organisational Knowledge &amp; Continuous Learning
          </h2>
          <p className="text-xs text-slate-500">
            Immutable policy versions, provenance tracking, disputed knowledge alerts, and reviewed
            case learnings.
          </p>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void load(searchQuery);
          }}
          className="flex items-center gap-2"
        >
          <div className="relative">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search knowledge..."
              className="rounded-lg border border-slate-300 bg-white pl-8 pr-3 py-1.5 text-xs text-slate-900"
            />
          </div>
          <button
            type="submit"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Search
          </button>
        </form>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700"
        >
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
            <BookOpen className="h-4 w-4 text-indigo-600" />
            Knowledge Records ({records.length})
          </h3>
          {loading ? (
            <p className="text-xs text-slate-500">Loading knowledge base...</p>
          ) : (
            <div className="space-y-2.5 max-h-[34rem] overflow-y-auto pr-1">
              {records.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => void selectRecord(r.id)}
                  className={`w-full text-left rounded-xl border p-3.5 shadow-xs text-xs space-y-1.5 transition ${
                    selectedDetail?.record.id === r.id
                      ? "border-indigo-400 bg-indigo-50/40"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">{r.title}</span>
                    <span
                      className={`rounded border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                        r.status === "disputed"
                          ? "border-rose-200 bg-rose-50 text-rose-700"
                          : r.status === "proposed"
                            ? "border-amber-200 bg-amber-50 text-amber-800"
                            : r.status === "outdated"
                              ? "border-slate-200 bg-slate-100 text-slate-600"
                              : "border-emerald-200 bg-emerald-50 text-emerald-700"
                      }`}
                    >
                      v{r.version} • {r.status}
                    </span>
                  </div>
                  <p className="line-clamp-2 text-slate-600">{r.content}</p>
                  <p className="text-[11px] text-slate-400">
                    {r.category} • provenance: {r.source_provenance}
                  </p>
                </button>
              ))}
            </div>
          )}

          {canPropose && (
            <form
              onSubmit={handleCreate}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs space-y-2.5 text-xs"
            >
              <h4 className="flex items-center gap-1.5 font-semibold text-slate-900">
                <Plus className="h-3.5 w-3.5 text-indigo-600" />
                Add Knowledge Record
              </h4>
              <input
                type="text"
                required
                minLength={3}
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="Title (e.g., After-hours escalation exception policy)"
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              />
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={newCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
                >
                  <option value="business_policy">Business Policy</option>
                  <option value="product_doc">Product Documentation</option>
                  <option value="historical_case">Historical Case Resolution</option>
                  <option value="approved_prd">Approved PRD</option>
                  <option value="operational_decision">Operational Decision</option>
                  <option value="human_feedback">Human Feedback</option>
                </select>
                <input
                  type="text"
                  value={newProvenance}
                  onChange={(e) => setNewProvenance(e.target.value)}
                  placeholder="Source provenance"
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
                />
              </div>
              <textarea
                required
                minLength={10}
                rows={3}
                value={newContent}
                onChange={(e) => setNewContent(e.target.value)}
                placeholder="Authoritative rule or validated resolution summary..."
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              />
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-indigo-600 px-3 py-1.5 font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {canApprove ? "Publish Verified v1" : "Submit Proposed Knowledge"}
              </button>
            </form>
          )}
        </div>

        <div className="space-y-4">
          {!selectedDetail ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-xs text-slate-500">
              Select a knowledge record on the left to inspect its immutable version history and
              governance controls.
            </div>
          ) : (
            <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
              <div className="flex items-start justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    {selectedDetail.record.title}
                  </h3>
                  <p className="text-[11px] text-slate-500">
                    slug: <span className="font-mono">{selectedDetail.record.slug}</span> •
                    verification: {selectedDetail.record.verification_status}
                  </p>
                </div>
                <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 uppercase font-semibold text-slate-700">
                  {selectedDetail.record.status}
                </span>
              </div>

              {selectedDetail.record.conflict_notes && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-900">
                  <p className="flex items-center gap-1 font-semibold">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-700" /> Contradiction /
                    Governance Note
                  </p>
                  <p className="mt-1">{selectedDetail.record.conflict_notes}</p>
                </div>
              )}

              <div className="space-y-2">
                <h4 className="flex items-center gap-1.5 font-semibold text-slate-800">
                  <History className="h-3.5 w-3.5 text-indigo-600" />
                  Immutable Version History ({selectedDetail.versions.length})
                </h4>
                <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                  {selectedDetail.versions.map((v) => (
                    <div
                      key={v.id}
                      className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-1"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-bold text-indigo-700">
                          v{v.version_number} ({v.status})
                        </span>
                        <span className="text-[10px] text-slate-500">{v.author_identity}</span>
                      </div>
                      <p className="whitespace-pre-wrap text-slate-700">{v.content}</p>
                      {v.change_reason && (
                        <p className="text-[10px] text-slate-500">Reason: {v.change_reason}</p>
                      )}
                      {canApprove && v.status === "proposed" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleApproveVersion(v.id)}
                          className="mt-1 inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-emerald-700"
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          Approve &amp; Activate v{v.version_number}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {canPropose && (
                <form
                  onSubmit={handleProposeVersion}
                  className="space-y-2 border-t border-slate-100 pt-3"
                >
                  <h4 className="font-semibold text-slate-900">Propose Immutable Update</h4>
                  <textarea
                    rows={3}
                    required
                    minLength={10}
                    value={updateContent}
                    onChange={(e) => setUpdateContent(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white p-2.5 text-slate-900"
                  />
                  <input
                    type="text"
                    required
                    minLength={5}
                    value={updateReason}
                    onChange={(e) => setUpdateReason(e.target.value)}
                    placeholder="Reason for new version"
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 font-medium text-indigo-700 hover:bg-indigo-100"
                  >
                    Submit Proposed Version
                  </button>
                </form>
              )}

              {canPropose && (
                <div className="space-y-2 border-t border-slate-100 pt-3">
                  <h4 className="font-semibold text-slate-900">
                    Flag Disputed / Outdated Content
                  </h4>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={flagNotes}
                      onChange={(e) => setFlagNotes(e.target.value)}
                      placeholder="Describe contradiction..."
                      className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
                    />
                    <button
                      type="button"
                      disabled={busy || flagNotes.trim().length < 5}
                      onClick={() => void handleFlagDispute()}
                      className="rounded-lg bg-amber-600 px-3 py-1.5 font-medium text-white hover:bg-amber-700 disabled:opacity-50"
                    >
                      Flag Disputed
                    </button>
                  </div>
                </div>
              )}

              {canApprove && selectedDetail.record.status === "disputed" && (
                <div className="space-y-2 border-t border-slate-100 pt-3">
                  <h4 className="font-semibold text-emerald-700">
                    Authorised Contradiction Resolution
                  </h4>
                  <input
                    type="text"
                    value={resolveNotes}
                    onChange={(e) => setResolveNotes(e.target.value)}
                    placeholder="Governance resolution rationale..."
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
                  />
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleResolveDispute("approve_current")}
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 font-medium text-white hover:bg-emerald-700"
                    >
                      Confirm Current Active
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleResolveDispute("mark_outdated")}
                      className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-100"
                    >
                      Mark Outdated
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
