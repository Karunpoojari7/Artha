"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";

interface CaseItem {
  id: string;
  case_number?: string;
  title: string;
  description?: string;
  category?: string;
  severity: string;
  priority_level: string;
  status: string;
  created_at: string;
}

interface EvidenceItem {
  id: string;
  title: string;
  category: string;
  original_filename?: string | null;
  sha256_hash?: string | null;
  access_classification?: string;
  created_at: string;
}

interface TimelineEvent {
  id: string;
  event_type: string;
  description?: string;
  actor_id?: string;
  created_at: string;
}

interface FindingItem {
  id: string;
  title: string;
  summary: string;
  finding_type?: string;
  created_at: string;
}

export default function CasesPage() {
  const { accessToken, user } = useAuth();
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [selected, setSelected] = useState<CaseItem | null>(null);
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);
  const [findings, setFindings] = useState<FindingItem[]>([]);
  const [reportJson, setReportJson] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  // Create case form
  const [newTitle, setNewTitle] = useState("");
  const [newCategory, setNewCategory] = useState("UPI_FRAUD");
  const [newSeverity, setNewSeverity] = useState("HIGH");
  const [newAlertId, setNewAlertId] = useState("");

  // Note / Finding / Status
  const [statusTarget, setStatusTarget] = useState("IN_PROGRESS");
  const [statusReason, setStatusReason] = useState("");
  const [noteBody, setNoteBody] = useState("");
  const [findingTitle, setFindingTitle] = useState("");
  const [findingSummary, setFindingSummary] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState("");

  const isAnalystOrAdmin = ["analyst", "admin"].includes(
    (user?.role ?? "").toLowerCase()
  );

  const loadCases = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<{ items?: CaseItem[] } | CaseItem[]>(
        "/cases",
        { token: accessToken }
      );
      setCases(Array.isArray(res) ? res : (res.items ?? []));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load cases."
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadCases();
    });
  }, [loadCases]);

  const selectCase = async (c: CaseItem) => {
    if (!accessToken) return;
    setSelected(c);
    setReportJson(null);
    setMsg(null);
    try {
      const [detailRes, tlRes] = await Promise.all([
        apiRequest<
          CaseItem & {
            evidence_items?: EvidenceItem[];
            findings?: FindingItem[];
          }
        >(`/cases/${c.id}`, { token: accessToken }),
        apiRequest<{ items?: TimelineEvent[] } | TimelineEvent[]>(
          `/cases/${c.id}/timeline`,
          { token: accessToken }
        ),
      ]);
      setSelected(detailRes);
      setEvidence(detailRes.evidence_items ?? []);
      setFindings(detailRes.findings ?? []);
      setTimeline(Array.isArray(tlRes) ? tlRes : (tlRes.items ?? []));
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to load case.");
    }
  };

  const createCase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !newTitle.trim()) return;
    setMsg(null);
    try {
      const priorityMap: Record<string, string> = {
        CRITICAL: "P1",
        HIGH: "P2",
        MEDIUM: "P3",
        LOW: "P4",
      };
      const created = await apiRequest<CaseItem>("/cases", {
        method: "POST",
        token: accessToken,
        body: {
          title: newTitle.trim(),
          description: `Investigation case opened via ARTHA Web Console: ${newTitle.trim()}`,
          category: newCategory,
          severity: newSeverity,
          priority_level: priorityMap[newSeverity] ?? "P3",
          alert_ids: newAlertId.trim() ? [newAlertId.trim()] : [],
        },
      });
      setNewTitle("");
      setNewAlertId("");
      await loadCases();
      await selectCase(created);
      setMsg("Investigation case created.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Case creation failed.");
    }
  };

  const updateStatus = async () => {
    if (!accessToken || !selected) return;
    try {
      await apiRequest(`/cases/${selected.id}/status`, {
        method: "POST",
        token: accessToken,
        body: {
          to_status: statusTarget,
          reason: statusReason || "Updated from Analyst Console",
          conclusion_category:
            statusTarget === "CLOSED" || statusTarget === "RESOLVED"
              ? "SUBSTANTIATED_LEAD"
              : undefined,
          conclusion_summary:
            statusTarget === "CLOSED" || statusTarget === "RESOLVED"
              ? statusReason || "Completed investigation"
              : undefined,
        },
      });
      setStatusReason("");
      await loadCases();
      await selectCase(selected);
      setMsg("Case status transitioned.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Transition rejected.");
    }
  };

  const uploadEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !selected || !uploadFile) return;
    const form = new FormData();
    form.append("category", "document");
    form.append("title", uploadTitle.trim() || uploadFile.name);
    form.append("description", "Uploaded via ARTHA Web Console");
    form.append("access_classification", "internal");
    form.append("file", uploadFile);
    try {
      await apiRequest(`/cases/${selected.id}/evidence/upload`, {
        method: "POST",
        token: accessToken,
        body: form,
      });
      setUploadFile(null);
      setUploadTitle("");
      await selectCase(selected);
      setMsg("Evidence uploaded with SHA-256 digest and custody record.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Evidence upload failed.");
    }
  };

  const addNote = async () => {
    if (!accessToken || !selected || !noteBody.trim()) return;
    try {
      await apiRequest(`/cases/${selected.id}/notes`, {
        method: "POST",
        token: accessToken,
        body: { body: noteBody.trim(), is_internal: true },
      });
      setNoteBody("");
      await selectCase(selected);
      setMsg("Investigation note recorded.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to save note.");
    }
  };

  const addFinding = async () => {
    if (!accessToken || !selected || !findingTitle.trim()) return;
    try {
      await apiRequest(`/cases/${selected.id}/findings`, {
        method: "POST",
        token: accessToken,
        body: {
          title: findingTitle.trim(),
          summary: findingSummary.trim() || "Investigator observation",
          finding_type: "INVESTIGATOR_OBSERVATION",
        },
      });
      setFindingTitle("");
      setFindingSummary("");
      await selectCase(selected);
      setMsg("Investigator finding recorded.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to add finding.");
    }
  };

  const loadReport = async () => {
    if (!accessToken || !selected) return;
    try {
      const rep = await apiRequest<Record<string, unknown>>(
        `/cases/${selected.id}/report`,
        { token: accessToken }
      );
      setReportJson(JSON.stringify(rep, null, 2));
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Report unavailable.");
    }
  };

  return (
    <AppShell title="Investigation Case Workspace" breadcrumb="Cases">
      <div className="mb-6 rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
          Open New Investigation Case
        </h2>
        <form
          onSubmit={(e) => void createCase(e)}
          className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-5"
        >
          <input
            type="text"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="Case title..."
            required
            className="rounded-md border border-slate-300 px-3 py-1.5 text-xs sm:col-span-2"
          />
          <select
            value={newCategory}
            onChange={(e) => setNewCategory(e.target.value)}
            className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="UPI_FRAUD">UPI_FRAUD</option>
            <option value="MULE_NETWORK">MULE_NETWORK</option>
            <option value="ACCOUNT_TAKEOVER">ACCOUNT_TAKEOVER</option>
            <option value="SUSPICIOUS_ACTIVITY">SUSPICIOUS_ACTIVITY</option>
          </select>
          <select
            value={newSeverity}
            onChange={(e) => setNewSeverity(e.target.value)}
            className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
          <button
            type="submit"
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800"
          >
            Create Case
          </button>
          <input
            type="text"
            value={newAlertId}
            onChange={(e) => setNewAlertId(e.target.value)}
            placeholder="Optional originating Alert ID..."
            className="rounded-md border border-slate-300 px-3 py-1.5 text-xs sm:col-span-5"
          />
        </form>
      </div>

      {msg ? (
        <div className="mb-4 rounded border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
          {msg}
        </div>
      ) : null}

      {loading ? (
        <LoadingState message="Loading investigation cases..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadCases()} />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-5">
            {cases.length === 0 ? (
              <EmptyState
                title="No cases created"
                description="Use the form above to open an investigation case."
              />
            ) : (
              <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-3 py-2 font-medium">Title</th>
                      <th className="px-3 py-2 font-medium">Severity</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {cases.map((c) => (
                      <tr
                        key={c.id}
                        onClick={() => void selectCase(c)}
                        className={`cursor-pointer hover:bg-slate-50 ${
                          selected?.id === c.id ? "bg-blue-50/50" : ""
                        }`}
                      >
                        <td className="px-3 py-2.5">
                          <p className="font-medium text-slate-900">{c.title}</p>
                          <p className="text-[11px] text-slate-500">
                            {c.case_number ?? c.id.slice(0, 10)}
                          </p>
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge value={c.severity} />
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge value={c.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="lg:col-span-7">
            {!selected ? (
              <EmptyState
                title="Select an investigation case"
                description="Inspect evidence, chain-of-custody, investigator findings, and case reports."
              />
            ) : (
              <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">
                      {selected.title}
                    </h2>
                    <p className="text-[11px] text-slate-500">
                      {selected.case_number ?? selected.id} &middot;{" "}
                      {formatTimestamp(selected.created_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge value={selected.severity} />
                    <StatusBadge value={selected.status} />
                    <button
                      type="button"
                      onClick={() => void loadReport()}
                      className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      Generate Report
                    </button>
                  </div>
                </div>

                {/* Lifecycle Transition */}
                <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 pb-3">
                  <select
                    value={statusTarget}
                    onChange={(e) => setStatusTarget(e.target.value)}
                    className="rounded border border-slate-300 px-2 py-1 text-xs"
                  >
                    <option value="ASSIGNED">ASSIGNED</option>
                    <option value="IN_PROGRESS">IN_PROGRESS</option>
                    <option value="PENDING_REVIEW">PENDING_REVIEW</option>
                    <option value="ESCALATED">ESCALATED</option>
                    <option value="RESOLVED">RESOLVED</option>
                    <option value="CLOSED">CLOSED</option>
                  </select>
                  <input
                    type="text"
                    value={statusReason}
                    onChange={(e) => setStatusReason(e.target.value)}
                    placeholder="Transition reason / conclusion..."
                    className="min-w-44 flex-1 rounded border border-slate-300 px-2.5 py-1 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => void updateStatus()}
                    className="rounded bg-blue-700 px-3 py-1 text-xs font-medium text-white hover:bg-blue-800"
                  >
                    Update Status
                  </button>
                </div>

                {/* Evidence Upload & Inventory */}
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Evidence Inventory ({evidence.length})
                  </h3>
                  <form
                    onSubmit={(e) => void uploadEvidence(e)}
                    className="mt-2 flex flex-wrap items-center gap-2"
                  >
                    <input
                      type="text"
                      value={uploadTitle}
                      onChange={(e) => setUploadTitle(e.target.value)}
                      placeholder="Evidence title..."
                      className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                    />
                    <input
                      type="file"
                      onChange={(e) =>
                        setUploadFile(e.target.files?.[0] ?? null)
                      }
                      className="text-xs text-slate-600"
                    />
                    <button
                      type="submit"
                      disabled={!uploadFile}
                      className="rounded bg-slate-800 px-3 py-1 text-xs font-medium text-white hover:bg-slate-900 disabled:opacity-50"
                    >
                      Upload Evidence
                    </button>
                  </form>
                  {evidence.length > 0 ? (
                    <ul className="mt-2 space-y-1.5 text-xs">
                      {evidence.map((ev) => (
                        <li
                          key={ev.id}
                          className="rounded border border-slate-100 bg-slate-50 p-2"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-medium text-slate-800">
                              {ev.title}
                            </span>
                            <span className="text-[11px] text-slate-500">
                              {ev.category}
                            </span>
                          </div>
                          {ev.sha256_hash ? (
                            <p className="mt-0.5 font-mono text-[10px] text-slate-500">
                              SHA-256: {ev.sha256_hash}
                            </p>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </div>

                {/* Findings & Notes */}
                <div className="grid grid-cols-1 gap-4 border-t border-slate-100 pt-3 sm:grid-cols-2">
                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Investigator Findings ({findings.length})
                    </h3>
                    <div className="mt-2 space-y-2">
                      <input
                        type="text"
                        value={findingTitle}
                        onChange={(e) => setFindingTitle(e.target.value)}
                        placeholder="Observation title..."
                        className="w-full rounded border border-slate-300 px-2.5 py-1 text-xs"
                      />
                      <input
                        type="text"
                        value={findingSummary}
                        onChange={(e) => setFindingSummary(e.target.value)}
                        placeholder="Observation summary..."
                        className="w-full rounded border border-slate-300 px-2.5 py-1 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => void addFinding()}
                        className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Record Observation
                      </button>
                    </div>
                  </div>

                  {isAnalystOrAdmin ? (
                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        Internal Case Note
                      </h3>
                      <textarea
                        rows={2}
                        value={noteBody}
                        onChange={(e) => setNoteBody(e.target.value)}
                        placeholder="Append internal investigation note..."
                        className="mt-2 w-full rounded border border-slate-300 px-2.5 py-1 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => void addNote()}
                        className="mt-1 rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Save Note
                      </button>
                    </div>
                  ) : null}
                </div>

                {/* Timeline */}
                <div className="border-t border-slate-100 pt-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Chronological Timeline ({timeline.length})
                  </h3>
                  <ul className="mt-2 max-h-40 space-y-1.5 overflow-y-auto text-xs">
                    {timeline.map((ev) => (
                      <li
                        key={ev.id}
                        className="flex items-center justify-between rounded border border-slate-100 px-2.5 py-1.5"
                      >
                        <span>
                          <strong className="text-slate-800">
                            {ev.event_type}
                          </strong>
                          {ev.description ? ` — ${ev.description}` : ""}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {formatTimestamp(ev.created_at)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>

                {reportJson ? (
                  <div className="border-t border-slate-100 pt-3">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Investigation Report Preview
                    </h3>
                    <pre className="mt-2 max-h-60 overflow-auto rounded bg-slate-900 p-3 text-[11px] text-slate-100">
                      {reportJson}
                    </pre>
                  </div>
                ) : null}
              </div>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}
