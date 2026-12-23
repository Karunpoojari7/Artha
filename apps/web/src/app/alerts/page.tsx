"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/AppShell";
import {
  InvestigationContextBar,
  useCaseQueryContext,
} from "@/components/InvestigationContextBar";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";
import { formatPaiseToINR, formatTimestamp } from "@/lib/format";

interface AlertItem {
  id: string;
  alert_type?: string;
  title: string;
  summary?: string;
  severity: string;
  priority_score?: number;
  status: string;
  assigned_to?: string | null;
  financial_exposure_minor?: number | null;
  created_at: string;
}

interface AlertDetail extends AlertItem {
  source_references?: Array<{
    id: string;
    source_module: string;
    source_type: string;
    source_id: string;
  }>;
}

interface CommentItem {
  id: string;
  author_id: string;
  body: string;
  is_internal: boolean;
  created_at: string;
}

export default function AlertsPage() {
  const { accessToken, user } = useAuth();
  const router = useRouter();
  const { caseId: queryCaseId } = useCaseQueryContext();
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [selected, setSelected] = useState<AlertDetail | null>(null);
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const [severityFilter, setSeverityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  const [reasonInput, setReasonInput] = useState("");
  const [targetStatus, setTargetStatus] = useState("IN_REVIEW");
  const [analystIdInput, setAnalystIdInput] = useState("");
  const [commentBody, setCommentBody] = useState("");
  const [isInternalNote, setIsInternalNote] = useState(false);

  const isAnalystOrAdmin = ["analyst", "admin"].includes(
    (user?.role ?? "").toLowerCase()
  );

  const loadAlerts = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (severityFilter) params.set("severity", severityFilter);
      if (statusFilter) params.set("status", statusFilter);
      const qs = params.toString() ? `?${params.toString()}` : "";
      const res = await apiRequest<{ items?: AlertItem[] } | AlertItem[]>(
        `/alerts${qs}`,
        { token: accessToken }
      );
      setAlerts(Array.isArray(res) ? res : (res.items ?? []));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load alerts."
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken, severityFilter, statusFilter]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadAlerts();
    });
  }, [loadAlerts]);

  const selectAlert = async (id: string) => {
    if (!accessToken) return;
    setActionMsg(null);
    try {
      const [detail, commRes] = await Promise.all([
        apiRequest<AlertDetail>(`/alerts/${id}`, { token: accessToken }),
        apiRequest<{ items?: CommentItem[] } | CommentItem[]>(
          `/alerts/${id}/comments`,
          { token: accessToken }
        ),
      ]);
      setSelected(detail);
      setComments(Array.isArray(commRes) ? commRes : (commRes.items ?? []));
    } catch (err) {
      setActionMsg(
        err instanceof ApiError ? err.message : "Could not load alert detail."
      );
    }
  };

  const runAlertAction = async (
    path: string,
    body?: Record<string, unknown>
  ) => {
    if (!accessToken || !selected) return;
    setActionMsg(null);
    try {
      await apiRequest(path, { method: "POST", token: accessToken, body });
      setReasonInput("");
      await loadAlerts();
      await selectAlert(selected.id);
      setActionMsg("Alert updated successfully.");
    } catch (err) {
      setActionMsg(
        err instanceof ApiError ? err.message : "Alert action failed."
      );
    }
  };

  const postComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !selected || !commentBody.trim()) return;
    await runAlertAction(`/alerts/${selected.id}/comments`, {
      body: commentBody.trim(),
      is_internal: isInternalNote,
    });
    setCommentBody("");
  };

  const openCaseFromAlert = async () => {
    if (!accessToken || !selected) return;
    setActionMsg(null);
    try {
      const priorityMap: Record<string, string> = {
        CRITICAL: "P1",
        HIGH: "P2",
        MEDIUM: "P3",
        LOW: "P4",
      };
      const created = await apiRequest<{ id: string }>("/cases", {
        method: "POST",
        token: accessToken,
        body: {
          title: `Case: ${selected.title}`,
          description: selected.summary || `Investigation opened from alert ${selected.id}`,
          category: selected.alert_type || "suspected_fraud",
          severity: selected.severity,
          priority_level: priorityMap[selected.severity] ?? "P2",
          alert_ids: [selected.id],
        },
      });
      router.push(`/cases?caseId=${created.id}`);
    } catch (err) {
      setActionMsg(
        err instanceof ApiError ? err.message : "Failed to open investigation case."
      );
    }
  };

  const filteredAlerts = alerts.filter((a) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      a.title.toLowerCase().includes(q) ||
      a.id.toLowerCase().includes(q) ||
      (a.summary ?? "").toLowerCase().includes(q)
    );
  });

  return (
    <AppShell title="Alert Management" breadcrumb="Alerts">
      <InvestigationContextBar activeStep="alert" caseId={queryCaseId} />
      <div className="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <input
          type="search"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Search alerts by title or ID..."
          className="min-w-52 flex-1 rounded-md border border-slate-300 px-3 py-1.5 text-xs focus:border-blue-700 focus:outline-none"
        />
        <select
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          aria-label="Filter by severity"
          className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
        >
          <option value="">All Severities</option>
          <option value="CRITICAL">CRITICAL</option>
          <option value="HIGH">HIGH</option>
          <option value="MEDIUM">MEDIUM</option>
          <option value="LOW">LOW</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by status"
          className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
        >
          <option value="">All Statuses</option>
          <option value="NEW">NEW</option>
          <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
          <option value="IN_REVIEW">IN_REVIEW</option>
          <option value="ESCALATED">ESCALATED</option>
          <option value="RESOLVED">RESOLVED</option>
          <option value="DISMISSED">DISMISSED</option>
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading alerts..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadAlerts()} />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-6">
            {filteredAlerts.length === 0 ? (
              <EmptyState
                title="No matching alerts"
                description="No alerts match the current filter criteria."
              />
            ) : (
              <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-3 py-2.5 font-medium">Alert</th>
                      <th className="px-3 py-2.5 font-medium">Severity</th>
                      <th className="px-3 py-2.5 font-medium">Status</th>
                      <th className="px-3 py-2.5 font-medium">Exposure</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredAlerts.map((a) => (
                      <tr
                        key={a.id}
                        onClick={() => void selectAlert(a.id)}
                        className={`cursor-pointer hover:bg-slate-50 ${
                          selected?.id === a.id ? "bg-blue-50/50" : ""
                        }`}
                      >
                        <td className="px-3 py-2.5">
                          <p className="font-medium text-slate-900">{a.title}</p>
                          <p className="text-[11px] text-slate-500">
                            {formatTimestamp(a.created_at)}
                          </p>
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge value={a.severity} />
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge value={a.status} />
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-slate-700">
                          {a.financial_exposure_minor != null
                            ? formatPaiseToINR(a.financial_exposure_minor)
                            : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="lg:col-span-6">
            {!selected ? (
              <EmptyState
                title="Select an alert"
                description="Choose an alert from the list to inspect source references, lifecycle controls, and investigation notes."
              />
            ) : (
              <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">
                      {selected.title}
                    </h2>
                    <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                      {selected.id}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge value={selected.severity} />
                    <StatusBadge value={selected.status} />
                    <button
                      type="button"
                      onClick={() => void openCaseFromAlert()}
                      className="rounded border border-blue-700 bg-blue-50 px-2.5 py-1 text-[11px] font-medium text-blue-800 hover:bg-blue-100"
                    >
                      Open Investigation Case
                    </button>
                  </div>
                </div>

                {selected.summary ? (
                  <p className="text-xs text-slate-700">{selected.summary}</p>
                ) : null}

                {actionMsg ? (
                  <div className="rounded border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
                    {actionMsg}
                  </div>
                ) : null}

                {/* Source References */}
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Source References
                  </h3>
                  {selected.source_references &&
                  selected.source_references.length > 0 ? (
                    <ul className="mt-2 space-y-1 text-xs">
                      {selected.source_references.map((ref) => (
                        <li
                          key={ref.id}
                          className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5"
                        >
                          <span className="font-medium text-slate-700">
                            {ref.source_module} · {ref.source_type}
                          </span>
                          <span className="font-mono text-[11px] text-slate-500">
                            {ref.source_id}
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1 text-xs text-slate-500">
                      No linked source references.
                    </p>
                  )}
                </div>

                {/* Lifecycle Controls */}
                <div className="space-y-2 border-t border-slate-100 pt-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Lifecycle &amp; Escalation
                  </h3>
                  <input
                    type="text"
                    value={reasonInput}
                    onChange={(e) => setReasonInput(e.target.value)}
                    placeholder="Reason for status change, resolution, or escalation..."
                    className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        void runAlertAction(`/alerts/${selected.id}/acknowledge`)
                      }
                      className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      Acknowledge
                    </button>
                    <select
                      value={targetStatus}
                      onChange={(e) => setTargetStatus(e.target.value)}
                      className="rounded border border-slate-300 px-2 py-1 text-xs"
                    >
                      <option value="IN_REVIEW">IN_REVIEW</option>
                      <option value="ESCALATED">ESCALATED</option>
                      <option value="RESOLVED">RESOLVED</option>
                      <option value="DISMISSED">DISMISSED</option>
                    </select>
                    <button
                      type="button"
                      onClick={() =>
                        void runAlertAction(`/alerts/${selected.id}/status`, {
                          to_status: targetStatus,
                          reason: reasonInput || "Updated via Web Console",
                        })
                      }
                      className="rounded bg-blue-700 px-2.5 py-1 text-xs font-medium text-white hover:bg-blue-800"
                    >
                      Apply Status
                    </button>
                    {isAnalystOrAdmin ? (
                      <button
                        type="button"
                        onClick={() =>
                          void runAlertAction(`/alerts/${selected.id}/escalate`, {
                            reason: reasonInput || "Escalated by analyst",
                          })
                        }
                        className="rounded bg-red-700 px-2.5 py-1 text-xs font-medium text-white hover:bg-red-800"
                      >
                        Escalate
                      </button>
                    ) : null}
                  </div>

                  {isAnalystOrAdmin ? (
                    <div className="mt-2 flex gap-2">
                      <input
                        type="text"
                        value={analystIdInput}
                        onChange={(e) => setAnalystIdInput(e.target.value)}
                        placeholder="Target Analyst User ID..."
                        className="flex-1 rounded-md border border-slate-300 px-2.5 py-1 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          void runAlertAction(`/alerts/${selected.id}/assign`, {
                            analyst_id: analystIdInput.trim(),
                            reason: reasonInput || "Assigned via console",
                          })
                        }
                        className="rounded border border-slate-300 bg-slate-800 px-3 py-1 text-xs font-medium text-white hover:bg-slate-900"
                      >
                        Assign
                      </button>
                    </div>
                  ) : null}
                </div>

                {/* Comments */}
                <div className="space-y-2 border-t border-slate-100 pt-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Investigation Comments
                  </h3>
                  <form onSubmit={(e) => void postComment(e)} className="space-y-2">
                    <textarea
                      rows={2}
                      value={commentBody}
                      onChange={(e) => setCommentBody(e.target.value)}
                      placeholder="Add a comment or analyst note..."
                      className="w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                    <div className="flex items-center justify-between">
                      {isAnalystOrAdmin ? (
                        <label className="flex items-center gap-1.5 text-xs text-slate-600">
                          <input
                            type="checkbox"
                            checked={isInternalNote}
                            onChange={(e) => setIsInternalNote(e.target.checked)}
                          />
                          Internal analyst note
                        </label>
                      ) : (
                        <span />
                      )}
                      <button
                        type="submit"
                        className="rounded bg-blue-700 px-3 py-1 text-xs font-medium text-white hover:bg-blue-800"
                      >
                        Post Comment
                      </button>
                    </div>
                  </form>
                  <ul className="max-h-40 space-y-1.5 overflow-y-auto">
                    {comments.map((c) => (
                      <li
                        key={c.id}
                        className="rounded border border-slate-100 bg-slate-50 p-2 text-xs"
                      >
                        <div className="flex items-center justify-between text-[11px] text-slate-500">
                          <span>
                            {c.is_internal ? "[INTERNAL] " : ""}
                            {c.author_id.slice(0, 8)}
                          </span>
                          <span>{formatTimestamp(c.created_at)}</span>
                        </div>
                        <p className="mt-1 whitespace-pre-wrap text-slate-800">
                          {c.body}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}
