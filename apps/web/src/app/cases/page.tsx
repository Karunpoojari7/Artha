"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Download, FileCheck2, Lock, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  InvestigationContextBar,
  useCaseQueryContext,
} from "@/components/InvestigationContextBar";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { useAuth } from "@/lib/auth-context";
import { API_BASE_URL, apiRequest, ApiError } from "@/lib/api";
import { formatPaiseToINR, formatTimestamp } from "@/lib/format";

interface CaseItem {
  id: string;
  case_number?: string;
  title: string;
  description?: string;
  category?: string;
  severity: string;
  priority_level: string;
  status: string;
  assigned_investigator_id?: string | null;
  supervisor_id?: string | null;
  conclusion_category?: string | null;
  conclusion_summary?: string | null;
  bank_complaint_ref?: string | null;
  created_at: string;
}

interface ReportEvidenceSummary {
  evidence_id: string;
  category: string;
  title: string;
  source_module: string;
  source_ref_id?: string | null;
  sha256_hash?: string | null;
  integrity_status: string;
  custody_event_count: number;
}

interface CaseReport {
  case_id: string;
  case_number: string;
  title: string;
  status: string;
  severity: string;
  conclusion_category?: string | null;
  conclusion_summary?: string | null;
  custody_chain_complete: boolean;
  custody_issues: string[];
  evidence_summary: ReportEvidenceSummary[];
  findings: Array<{
    finding_id: string;
    title: string;
    description?: string;
    category?: string;
    evidential_strength?: string;
    review_status?: string;
  }>;
  timeline_event_count?: number;
}

interface CustodyEvent {
  id: string;
  evidence_id: string;
  event_type: string;
  actor_id: string;
  reason: string;
  integrity_hash?: string | null;
  created_at: string;
}

interface TimelineEvent {
  id: string;
  event_type: string;
  event_origin?: string;
  summary?: string;
  description?: string;
  created_at: string;
}

interface CaseNoteItem {
  id: string;
  note_type: string;
  is_internal: boolean;
  body: string;
  created_at: string;
}

interface CaseTaskItem {
  id: string;
  title: string;
  status: string;
  created_at: string;
}

interface AlertOption {
  id: string;
  title: string;
  severity: string;
  status: string;
}

interface TransactionSummary {
  id: string;
  amount_minor: number;
  direction: string;
  transaction_type: string;
  counterparty_name?: string | null;
  occurred_at: string;
}

interface IntelIndicatorSummary {
  id: string;
  indicator_type: string;
  protected_value: string;
  verification_status: string;
  epistemic_class: string;
  linked_case_id?: string | null;
}

type WorkspaceTab = "overview" | "evidence" | "notes" | "findings" | "report";

export default function CasesPage() {
  const { accessToken, user } = useAuth();
  const { caseId: queryCaseId, tab: queryTab } = useCaseQueryContext();

  const [cases, setCases] = useState<CaseItem[]>([]);
  const [selected, setSelected] = useState<CaseItem | null>(null);
  const [manualTab, setManualTab] = useState<WorkspaceTab | null>(null);
  const activeTab: WorkspaceTab =
    manualTab ??
    (queryTab && ["overview", "evidence", "notes", "findings", "report"].includes(queryTab)
      ? (queryTab as WorkspaceTab)
      : "overview");
  const [report, setReport] = useState<CaseReport | null>(null);
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);
  const [notes, setNotes] = useState<CaseNoteItem[]>([]);
  const [tasks, setTasks] = useState<CaseTaskItem[]>([]);
  const [alerts, setAlerts] = useState<AlertOption[]>([]);
  const [transactions, setTransactions] = useState<TransactionSummary[]>([]);
  const [intelIndicators, setIntelIndicators] = useState<IntelIndicatorSummary[]>([]);
  const [custodyByEvidence, setCustodyByEvidence] = useState<Record<string, CustodyEvent[]>>({});

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  // Create case form
  const [newTitle, setNewTitle] = useState("");
  const [newCategory, setNewCategory] = useState("UPI_FRAUD");
  const [newSeverity, setNewSeverity] = useState("HIGH");
  const [newAlertId, setNewAlertId] = useState("");

  // Lifecycle & Assignment
  const [statusTarget, setStatusTarget] = useState("IN_PROGRESS");
  const [statusReason, setStatusReason] = useState("");
  const [conclusionCategory, setConclusionCategory] = useState("suspicious_activity_identified");
  const [investigatorId, setInvestigatorId] = useState("");
  const [assignReason, setAssignReason] = useState("");
  const [linkAlertId, setLinkAlertId] = useState("");

  // Evidence upload & reference & custody
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState("");
  const [refSourceModule, setRefSourceModule] = useState("ARTHA_CONNECT");
  const [refCategory, setRefCategory] = useState("transaction");
  const [refSourceId, setRefSourceId] = useState("");
  const [refTitle, setRefTitle] = useState("");
  const [custodyReason, setCustodyReason] = useState("");
  const [custodyEventType, setCustodyEventType] = useState("accessed");

  // Notes, Tasks, Findings
  const [noteBody, setNoteBody] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [findingTitle, setFindingTitle] = useState("");
  const [findingDescription, setFindingDescription] = useState("");
  const [findingStrength, setFindingStrength] = useState("moderate");
  const [findingEvidenceId, setFindingEvidenceId] = useState("");

  const isAnalystOrAdmin = ["analyst", "admin"].includes(
    (user?.role ?? "").toLowerCase()
  );

  const selectCase = useCallback(
    async (c: CaseItem) => {
      if (!accessToken) return;
      setSelected(c);
      setMsg(null);
      try {
        const [detailRes, tlRes, repRes, notesRes, alRes, txRes, indRes] =
          await Promise.allSettled([
            apiRequest<CaseItem>(`/cases/${c.id}`, { token: accessToken }),
            apiRequest<{ items?: TimelineEvent[] } | TimelineEvent[]>(
              `/cases/${c.id}/timeline`,
              { token: accessToken }
            ),
            apiRequest<CaseReport>(`/cases/${c.id}/report`, {
              token: accessToken,
            }),
            apiRequest<CaseNoteItem[]>(`/cases/${c.id}/notes`, {
              token: accessToken,
            }),
            apiRequest<{ items?: AlertOption[] } | AlertOption[]>("/alerts?limit=25", {
              token: accessToken,
            }),
            apiRequest<{ items?: TransactionSummary[] } | TransactionSummary[]>(
              "/transactions?limit=15",
              { token: accessToken }
            ),
            apiRequest<{ items?: IntelIndicatorSummary[] }>(
              `/intel/indicators?linked_case_id=${c.id}`,
              { token: accessToken }
            ),
          ]);

        if (detailRes.status === "fulfilled") {
          setSelected(detailRes.value);
        }
        if (tlRes.status === "fulfilled") {
          setTimeline(Array.isArray(tlRes.value) ? tlRes.value : (tlRes.value.items ?? []));
        }
        if (repRes.status === "fulfilled") {
          setReport(repRes.value);
          if (repRes.value.evidence_summary?.length > 0) {
            setFindingEvidenceId((prev) => prev || repRes.value.evidence_summary[0].evidence_id);
          }
        }
        if (notesRes.status === "fulfilled") {
          setNotes(Array.isArray(notesRes.value) ? notesRes.value : []);
        }
        if (alRes.status === "fulfilled") {
          setAlerts(Array.isArray(alRes.value) ? alRes.value : (alRes.value.items ?? []));
        }
        if (txRes.status === "fulfilled") {
          setTransactions(Array.isArray(txRes.value) ? txRes.value : (txRes.value.items ?? []));
        }
        if (indRes.status === "fulfilled") {
          setIntelIndicators(indRes.value.items ?? []);
        }
      } catch (err) {
        setMsg(err instanceof ApiError ? err.message : "Failed to load case.");
      }
    },
    [accessToken]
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
      const list = Array.isArray(res) ? res : (res.items ?? []);
      setCases(list);
      if (queryCaseId) {
        const match = list.find((c) => c.id === queryCaseId);
        if (match) {
          void selectCase(match);
        }
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load cases."
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken, queryCaseId, selectCase]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadCases();
    });
  }, [loadCases]);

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
          reason: statusReason.trim() || "Updated from Investigation Workspace",
          conclusion_category:
            statusTarget === "CLOSED" || statusTarget === "RESOLVED"
              ? conclusionCategory
              : undefined,
          conclusion_summary:
            statusTarget === "CLOSED" || statusTarget === "RESOLVED"
              ? statusReason.trim() || "Investigation concluded by analyst"
              : undefined,
        },
      });
      setStatusReason("");
      await loadCases();
      await selectCase(selected);
      setMsg(`Case transitioned to ${statusTarget}.`);
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Transition rejected.");
    }
  };

  const assignInvestigator = async () => {
    if (!accessToken || !selected) return;
    try {
      await apiRequest(`/cases/${selected.id}/assign`, {
        method: "POST",
        token: accessToken,
        body: {
          investigator_id: investigatorId.trim() || user?.id,
          reason: assignReason.trim() || "Assigned from Investigation Workspace",
        },
      });
      setAssignReason("");
      await selectCase(selected);
      setMsg("Investigator assignment updated.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Assignment failed.");
    }
  };

  const linkAlert = async () => {
    if (!accessToken || !selected || !linkAlertId) return;
    try {
      await apiRequest(`/cases/${selected.id}/alerts`, {
        method: "POST",
        token: accessToken,
        body: { alert_id: linkAlertId },
      });
      setLinkAlertId("");
      await selectCase(selected);
      setMsg("Alert linked to investigation case.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to link alert.");
    }
  };

  const uploadEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !selected || !uploadFile) return;
    const form = new FormData();
    form.append("category", "document");
    form.append("title", uploadTitle.trim() || uploadFile.name);
    form.append("description", "Uploaded via ARTHA Investigation Workspace");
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
      setMsg("Evidence uploaded, AES-256-GCM encrypted, and SHA-256 recorded.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Evidence upload failed.");
    }
  };

  const referenceEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !selected || !refSourceId.trim()) return;
    try {
      await apiRequest(`/cases/${selected.id}/evidence/reference`, {
        method: "POST",
        token: accessToken,
        body: {
          category: refCategory,
          title: refTitle.trim() || `${refSourceModule} ${refCategory} reference`,
          description: "Referenced from Investigation Workspace",
          source_module: refSourceModule,
          source_ref_id: refSourceId.trim(),
          access_classification: "internal",
        },
      });
      setRefSourceId("");
      setRefTitle("");
      await selectCase(selected);
      setMsg("Platform evidence reference attached to case.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to attach evidence reference.");
    }
  };

  const downloadEvidence = async (evidenceId: string, title: string) => {
    if (!accessToken || !selected) return;
    try {
      const resp = await fetch(
        `${API_BASE_URL}/cases/${selected.id}/evidence/${evidenceId}/download`,
        { headers: { Authorization: `Bearer ${accessToken}` } }
      );
      if (!resp.ok) {
        throw new Error(`Download failed (${resp.status})`);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = title.replace(/[^A-Za-z0-9._-]+/g, "_");
      a.click();
      URL.revokeObjectURL(url);
      setMsg("Evidence decrypted, SHA-256 verified, and downloaded.");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Download failed.");
    }
  };

  const loadCustodyChain = async (evidenceId: string) => {
    if (!accessToken || !selected) return;
    try {
      const items = await apiRequest<CustodyEvent[]>(
        `/cases/${selected.id}/evidence/${evidenceId}/custody`,
        { token: accessToken }
      );
      setCustodyByEvidence((prev) => ({ ...prev, [evidenceId]: items }));
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Unable to load custody events.");
    }
  };

  const addCustodyEvent = async (evidenceId: string) => {
    if (!accessToken || !selected) return;
    try {
      await apiRequest(`/cases/${selected.id}/evidence/${evidenceId}/custody`, {
        method: "POST",
        token: accessToken,
        body: {
          event_type: custodyEventType,
          reason: custodyReason.trim() || "Inspected in Investigation Workspace",
        },
      });
      setCustodyReason("");
      await loadCustodyChain(evidenceId);
      await selectCase(selected);
      setMsg("Chain-of-custody event recorded.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to record custody event.");
    }
  };

  const addNote = async () => {
    if (!accessToken || !selected || !noteBody.trim()) return;
    try {
      await apiRequest(`/cases/${selected.id}/notes`, {
        method: "POST",
        token: accessToken,
        body: { note_type: "observation", body: noteBody.trim(), is_internal: true },
      });
      setNoteBody("");
      await selectCase(selected);
      setMsg("Investigation note recorded.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to save note.");
    }
  };

  const addTask = async () => {
    if (!accessToken || !selected || !taskTitle.trim()) return;
    try {
      const created = await apiRequest<CaseTaskItem>(`/cases/${selected.id}/tasks`, {
        method: "POST",
        token: accessToken,
        body: { title: taskTitle.trim(), assigned_to: user?.id },
      });
      setTasks((prev) => [created, ...prev]);
      setTaskTitle("");
      await selectCase(selected);
      setMsg("Investigation task created.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to create task.");
    }
  };

  const addFinding = async () => {
    if (!accessToken || !selected || !findingTitle.trim() || !findingEvidenceId) {
      setMsg("Select supporting evidence and enter a finding title.");
      return;
    }
    try {
      await apiRequest(`/cases/${selected.id}/findings`, {
        method: "POST",
        token: accessToken,
        body: {
          title: findingTitle.trim(),
          description: findingDescription.trim() || "Investigator observation recorded from workspace",
          category: selected.category || "suspected_fraud",
          evidential_strength: findingStrength,
          supporting_evidence_ids: [findingEvidenceId],
          transaction_refs: [],
        },
      });
      setFindingTitle("");
      setFindingDescription("");
      await selectCase(selected);
      setMsg("Investigator finding recorded.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to add finding.");
    }
  };

  const activeWorkflowStep =
    activeTab === "evidence"
      ? "evidence"
      : activeTab === "findings"
        ? "findings"
        : activeTab === "report"
          ? "report"
          : "case";

  const evidenceList = report?.evidence_summary ?? [];
  const findingsList = report?.findings ?? [];

  return (
    <AppShell title="Investigation Case Workspace" breadcrumb="Investigations">
      <InvestigationContextBar
        activeStep={activeWorkflowStep}
        caseId={selected?.id ?? queryCaseId}
        caseLabel={selected?.case_number}
      />

      <Card className="mb-6">
        <CardHeader title="Open New Investigation Case" />
        <CardBody>
          <form
            onSubmit={(e) => void createCase(e)}
            className="grid grid-cols-1 gap-3 sm:grid-cols-5"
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
            <Button type="submit" size="sm">
              Create Case
            </Button>
            <input
              type="text"
              value={newAlertId}
              onChange={(e) => setNewAlertId(e.target.value)}
              placeholder="Optional originating Alert ID..."
              className="rounded-md border border-slate-300 px-3 py-1.5 text-xs sm:col-span-5"
            />
          </form>
        </CardBody>
      </Card>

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
          <div className="lg:col-span-4">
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
                      <th className="px-3 py-2 font-medium">Case</th>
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
                          selected?.id === c.id ? "bg-blue-50/60" : ""
                        }`}
                      >
                        <td className="px-3 py-2.5">
                          <p className="font-medium text-slate-900">{c.title}</p>
                          <p className="text-[11px] text-slate-500">
                            {c.case_number ?? c.id.slice(0, 10)} &middot; {c.priority_level}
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

          <div className="lg:col-span-8">
            {!selected ? (
              <EmptyState
                title="Select an investigation case"
                description="Inspect evidence, chain-of-custody, linked alerts, investigator findings, and case reports."
              />
            ) : (
              <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900">
                      {selected.title}
                    </h2>
                    <p className="text-[11px] text-slate-500">
                      {selected.case_number ?? selected.id} &middot; Priority{" "}
                      {selected.priority_level} &middot;{" "}
                      {formatTimestamp(selected.created_at)}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge value={selected.severity} />
                    <StatusBadge value={selected.status} />
                    {report ? (
                      <span
                        className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium ${
                          report.custody_chain_complete
                            ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                            : "border-amber-200 bg-amber-50 text-amber-800"
                        }`}
                      >
                        <ShieldCheck className="h-3 w-3" />
                        {report.custody_chain_complete ? "Custody Verified" : "Custody Review"}
                      </span>
                    ) : null}
                  </div>
                </div>

                {/* Section Tabs */}
                <div className="flex flex-wrap gap-1 border-b border-slate-200 pb-2 text-xs">
                  {(
                    [
                      ["overview", "Overview & Links"],
                      ["evidence", `Evidence & Custody (${evidenceList.length})`],
                      ["notes", `Notes & Tasks (${notes.length})`],
                      ["findings", `Findings (${findingsList.length})`],
                      ["report", "Report"],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setManualTab(key)}
                      className={`rounded-md px-3 py-1.5 font-medium transition-colors ${
                        activeTab === key
                          ? "bg-slate-900 text-white"
                          : "text-slate-600 hover:bg-slate-100"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                {activeTab === "overview" ? (
                  <div className="space-y-4">
                    {isAnalystOrAdmin ? (
                      <div className="grid grid-cols-1 gap-3 rounded-md border border-slate-200 bg-slate-50/70 p-3 sm:grid-cols-2">
                        <div className="space-y-2">
                          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                            Lifecycle Transition
                          </p>
                          <div className="flex flex-wrap gap-2">
                            <select
                              value={statusTarget}
                              onChange={(e) => setStatusTarget(e.target.value)}
                              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                            >
                              <option value="ASSIGNED">ASSIGNED</option>
                              <option value="IN_PROGRESS">IN_PROGRESS</option>
                              <option value="PENDING_REVIEW">PENDING_REVIEW</option>
                              <option value="ESCALATED">ESCALATED</option>
                              <option value="RESOLVED">RESOLVED</option>
                              <option value="CLOSED">CLOSED</option>
                              <option value="REOPENED">REOPENED</option>
                            </select>
                            {statusTarget === "RESOLVED" || statusTarget === "CLOSED" ? (
                              <select
                                value={conclusionCategory}
                                onChange={(e) => setConclusionCategory(e.target.value)}
                                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                              >
                                <option value="suspicious_activity_identified">suspicious_activity_identified</option>
                                <option value="insufficient_evidence">insufficient_evidence</option>
                                <option value="false_positive">false_positive</option>
                                <option value="no_suspicious_activity_established">no_suspicious_activity_established</option>
                                <option value="further_investigation_required">further_investigation_required</option>
                              </select>
                            ) : null}
                          </div>
                          <div className="flex gap-2">
                            <input
                              type="text"
                              value={statusReason}
                              onChange={(e) => setStatusReason(e.target.value)}
                              placeholder="Transition reason (min 5 chars)..."
                              className="flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                            />
                            <Button size="sm" onClick={() => void updateStatus()}>
                              Update Status
                            </Button>
                          </div>
                        </div>

                        <div className="space-y-2">
                          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                            Investigator Assignment
                          </p>
                          <p className="text-[11px] text-slate-600">
                            Current Investigator:{" "}
                            <span className="font-mono">
                              {selected.assigned_investigator_id
                                ? `${selected.assigned_investigator_id.slice(0, 8)}...`
                                : "Unassigned"}
                            </span>
                          </p>
                          <div className="flex gap-2">
                            <input
                              type="text"
                              value={investigatorId}
                              onChange={(e) => setInvestigatorId(e.target.value)}
                              placeholder="Investigator UUID (blank = self)"
                              className="flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                            />
                            <Button size="sm" variant="secondary" onClick={() => void assignInvestigator()}>
                              Assign
                            </Button>
                          </div>
                        </div>
                      </div>
                    ) : null}

                    {/* Linked Alerts & Context Modules */}
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                      <div className="rounded-md border border-slate-200 p-3">
                        <div className="flex items-center justify-between">
                          <h3 className="text-xs font-semibold text-slate-800">
                            Link Alert to Case
                          </h3>
                          <Link
                            href={`/alerts?caseId=${selected.id}`}
                            className="text-[11px] font-medium text-blue-700 hover:underline"
                          >
                            Open Alerts
                          </Link>
                        </div>
                        <div className="mt-2 flex gap-2">
                          <select
                            value={linkAlertId}
                            onChange={(e) => setLinkAlertId(e.target.value)}
                            className="flex-1 rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                          >
                            <option value="">Select alert...</option>
                            {alerts.map((al) => (
                              <option key={al.id} value={al.id}>
                                [{al.severity}] {al.title}
                              </option>
                            ))}
                          </select>
                          <Button size="sm" variant="secondary" onClick={() => void linkAlert()}>
                            Link
                          </Button>
                        </div>
                      </div>

                      <div className="rounded-md border border-slate-200 p-3">
                        <div className="flex items-center justify-between">
                          <h3 className="text-xs font-semibold text-slate-800">
                            Linked INTEL Indicators ({intelIndicators.length})
                          </h3>
                          <Link
                            href={`/intel?caseId=${selected.id}`}
                            className="text-[11px] font-medium text-blue-700 hover:underline"
                          >
                            Open INTEL
                          </Link>
                        </div>
                        {intelIndicators.length === 0 ? (
                          <p className="mt-2 text-[11px] text-slate-500">
                            No INTEL indicators linked to this case yet.
                          </p>
                        ) : (
                          <ul className="mt-2 space-y-1 text-[11px]">
                            {intelIndicators.slice(0, 4).map((ind) => (
                              <li key={ind.id} className="flex items-center justify-between">
                                <span className="truncate font-mono text-slate-700">
                                  {ind.indicator_type}: {ind.protected_value}
                                </span>
                                <StatusBadge value={ind.verification_status} />
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>

                    {/* Related Transactions & TRACE link */}
                    <div className="rounded-md border border-slate-200 p-3">
                      <div className="flex items-center justify-between">
                        <h3 className="text-xs font-semibold text-slate-800">
                          Recent Scope Transactions ({transactions.length})
                        </h3>
                        <div className="flex gap-3 text-[11px] font-medium text-blue-700">
                          <Link href={`/transactions?caseId=${selected.id}`} className="hover:underline">
                            Transactions
                          </Link>
                          <Link href={`/trace?caseId=${selected.id}`} className="hover:underline">
                            TRACE Graph
                          </Link>
                        </div>
                      </div>
                      {transactions.length === 0 ? (
                        <p className="mt-2 text-[11px] text-slate-500">
                          No transactions available in scope.
                        </p>
                      ) : (
                        <div className="mt-2 max-h-40 overflow-y-auto">
                          <table className="w-full text-left text-[11px]">
                            <thead className="text-slate-500">
                              <tr>
                                <th className="py-1">Counterparty</th>
                                <th className="py-1">Direction</th>
                                <th className="py-1">Amount</th>
                                <th className="py-1">Occurred</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {transactions.slice(0, 6).map((tx) => (
                                <tr key={tx.id}>
                                  <td className="py-1 font-medium text-slate-800">
                                    {tx.counterparty_name || tx.transaction_type}
                                  </td>
                                  <td className="py-1">
                                    <StatusBadge value={tx.direction} />
                                  </td>
                                  <td className="py-1 tabular-nums">
                                    {formatPaiseToINR(tx.amount_minor)}
                                  </td>
                                  <td className="py-1 text-slate-500">
                                    {formatTimestamp(tx.occurred_at)}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>

                    {/* Timeline */}
                    <div className="border-t border-slate-100 pt-3">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        Chronological Timeline ({timeline.length})
                      </h3>
                      <ul className="mt-2 max-h-44 space-y-1.5 overflow-y-auto text-xs">
                        {timeline.map((ev) => (
                          <li
                            key={ev.id}
                            className="flex items-center justify-between rounded border border-slate-100 px-2.5 py-1.5"
                          >
                            <span>
                              <strong className="text-slate-800">{ev.event_type}</strong>
                              {ev.summary || ev.description
                                ? ` — ${ev.summary || ev.description}`
                                : ""}
                            </span>
                            <span className="text-[11px] text-slate-400">
                              {formatTimestamp(ev.created_at)}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                ) : null}

                {activeTab === "evidence" ? (
                  <div className="space-y-4">
                    <form
                      onSubmit={(e) => void uploadEvidence(e)}
                      className="flex flex-wrap items-center gap-2 rounded-md border border-slate-200 bg-slate-50 p-3"
                    >
                      <input
                        type="text"
                        value={uploadTitle}
                        onChange={(e) => setUploadTitle(e.target.value)}
                        placeholder="Evidence title..."
                        className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                      />
                      <input
                        type="file"
                        onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                        className="text-xs text-slate-600"
                      />
                      <Button type="submit" size="sm" disabled={!uploadFile}>
                        Upload Evidence
                      </Button>
                    </form>

                    <form
                      onSubmit={(e) => void referenceEvidence(e)}
                      className="grid grid-cols-1 gap-2 rounded-md border border-slate-200 p-3 sm:grid-cols-4"
                    >
                      <select
                        value={refSourceModule}
                        onChange={(e) => setRefSourceModule(e.target.value)}
                        className="rounded border border-slate-300 px-2 py-1 text-xs"
                      >
                        <option value="ARTHA_CONNECT">ARTHA_CONNECT</option>
                        <option value="ARTHA_SENTINEL">ARTHA_SENTINEL</option>
                        <option value="ARTHA_TRACE">ARTHA_TRACE</option>
                        <option value="ARTHA_ALERT">ARTHA_ALERT</option>
                      </select>
                      <select
                        value={refCategory}
                        onChange={(e) => setRefCategory(e.target.value)}
                        className="rounded border border-slate-300 px-2 py-1 text-xs"
                      >
                        <option value="transaction">transaction</option>
                        <option value="risk_assessment">risk_assessment</option>
                        <option value="relationship">relationship</option>
                        <option value="alert">alert</option>
                      </select>
                      <input
                        type="text"
                        value={refSourceId}
                        onChange={(e) => setRefSourceId(e.target.value)}
                        placeholder="Source record UUID..."
                        className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                      />
                      <Button type="submit" size="sm" variant="secondary">
                        Attach Reference
                      </Button>
                    </form>

                    {evidenceList.length === 0 ? (
                      <EmptyState
                        title="No evidence items yet"
                        description="Upload a file (AES-256-GCM encrypted) or attach a platform record reference."
                      />
                    ) : (
                      <ul className="space-y-2 text-xs">
                        {evidenceList.map((ev) => (
                          <li
                            key={ev.evidence_id}
                            className="rounded-md border border-slate-200 bg-white p-3"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div>
                                <p className="font-semibold text-slate-900">{ev.title}</p>
                                <p className="text-[11px] text-slate-500">
                                  {ev.category} &middot; {ev.source_module} &middot; Custody events:{" "}
                                  {ev.custody_event_count}
                                </p>
                              </div>
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700">
                                  <Lock className="h-3 w-3 text-blue-700" />
                                  {ev.sha256_hash ? "AES-256-GCM" : "Reference"}
                                </span>
                                <span
                                  className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium ${
                                    ev.integrity_status === "verified"
                                      ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                                      : ev.integrity_status === "corrupted_or_missing"
                                        ? "border-red-200 bg-red-50 text-red-800"
                                        : "border-slate-200 bg-slate-50 text-slate-700"
                                  }`}
                                >
                                  <FileCheck2 className="h-3 w-3" />
                                  {ev.integrity_status}
                                </span>
                                {ev.sha256_hash ? (
                                  <button
                                    type="button"
                                    onClick={() => void downloadEvidence(ev.evidence_id, ev.title)}
                                    className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                                  >
                                    <Download className="h-3 w-3" />
                                    Download
                                  </button>
                                ) : null}
                                <button
                                  type="button"
                                  onClick={() => void loadCustodyChain(ev.evidence_id)}
                                  className="rounded border border-slate-300 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                                >
                                  Custody ({ev.custody_event_count})
                                </button>
                              </div>
                            </div>
                            {ev.sha256_hash ? (
                              <p className="mt-1 font-mono text-[10px] text-slate-500">
                                SHA-256: {ev.sha256_hash}
                              </p>
                            ) : null}

                            {custodyByEvidence[ev.evidence_id] ? (
                              <div className="mt-2 rounded border border-slate-100 bg-slate-50 p-2">
                                <p className="font-semibold text-slate-700">
                                  Chain of Custody
                                </p>
                                <ul className="mt-1 space-y-1 text-[11px]">
                                  {custodyByEvidence[ev.evidence_id].map((ce) => (
                                    <li key={ce.id} className="flex justify-between gap-2">
                                      <span>
                                        <strong>{ce.event_type}</strong> &mdash; {ce.reason}
                                      </span>
                                      <span className="text-slate-400">
                                        {formatTimestamp(ce.created_at)}
                                      </span>
                                    </li>
                                  ))}
                                </ul>
                                {isAnalystOrAdmin ? (
                                  <div className="mt-2 flex flex-wrap gap-2">
                                    <select
                                      value={custodyEventType}
                                      onChange={(e) => setCustodyEventType(e.target.value)}
                                      className="rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px]"
                                    >
                                      <option value="accessed">accessed</option>
                                      <option value="legal_hold">legal_hold</option>
                                      <option value="transferred">transferred</option>
                                      <option value="released">released</option>
                                    </select>
                                    <input
                                      type="text"
                                      value={custodyReason}
                                      onChange={(e) => setCustodyReason(e.target.value)}
                                      placeholder="Custody reason..."
                                      className="flex-1 rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px]"
                                    />
                                    <Button
                                      size="sm"
                                      variant="secondary"
                                      onClick={() => void addCustodyEvent(ev.evidence_id)}
                                    >
                                      Record Custody
                                    </Button>
                                  </div>
                                ) : null}
                              </div>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ) : null}

                {activeTab === "notes" ? (
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        Case Notes ({notes.length})
                      </h3>
                      <textarea
                        rows={2}
                        value={noteBody}
                        onChange={(e) => setNoteBody(e.target.value)}
                        placeholder="Append internal investigation note..."
                        className="mt-2 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                      />
                      <Button size="sm" className="mt-1.5" onClick={() => void addNote()}>
                        Save Note
                      </Button>
                      <ul className="mt-3 space-y-1.5 text-xs">
                        {notes.map((n) => (
                          <li key={n.id} className="rounded border border-slate-100 bg-slate-50 p-2">
                            <p className="text-slate-800">{n.body}</p>
                            <p className="mt-0.5 text-[10px] text-slate-400">
                              {n.note_type} &middot; {formatTimestamp(n.created_at)}
                            </p>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        Investigation Tasks
                      </h3>
                      {isAnalystOrAdmin ? (
                        <div className="mt-2 flex gap-2">
                          <input
                            type="text"
                            value={taskTitle}
                            onChange={(e) => setTaskTitle(e.target.value)}
                            placeholder="Task title (e.g., Verify beneficiary KYC)..."
                            className="flex-1 rounded border border-slate-300 px-2.5 py-1 text-xs"
                          />
                          <Button size="sm" variant="secondary" onClick={() => void addTask()}>
                            Add Task
                          </Button>
                        </div>
                      ) : null}
                      <p className="mt-1 text-[10px] text-slate-400">
                        Tasks created in this session are persisted via POST /cases/{`{id}`}/tasks (backend does not expose a task list GET endpoint).
                      </p>
                      <ul className="mt-2 space-y-1.5 text-xs">
                        {tasks.map((t) => (
                          <li key={t.id} className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 p-2">
                            <span className="font-medium text-slate-800">{t.title}</span>
                            <StatusBadge value={t.status} />
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                ) : null}

                {activeTab === "findings" ? (
                  <div className="space-y-4">
                    {isAnalystOrAdmin ? (
                      <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3">
                        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                          Record Investigator Finding
                        </h3>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          <input
                            type="text"
                            value={findingTitle}
                            onChange={(e) => setFindingTitle(e.target.value)}
                            placeholder="Finding title..."
                            className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                          />
                          <select
                            value={findingStrength}
                            onChange={(e) => setFindingStrength(e.target.value)}
                            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                          >
                            <option value="strong">strong</option>
                            <option value="moderate">moderate</option>
                            <option value="preliminary">preliminary</option>
                          </select>
                        </div>
                        <select
                          value={findingEvidenceId}
                          onChange={(e) => setFindingEvidenceId(e.target.value)}
                          className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                        >
                          <option value="">Select supporting evidence item...</option>
                          {evidenceList.map((ev) => (
                            <option key={ev.evidence_id} value={ev.evidence_id}>
                              {ev.title} ({ev.category})
                            </option>
                          ))}
                        </select>
                        <textarea
                          rows={2}
                          value={findingDescription}
                          onChange={(e) => setFindingDescription(e.target.value)}
                          placeholder="Detailed investigator observation..."
                          className="w-full rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                        />
                        <Button size="sm" onClick={() => void addFinding()}>
                          Record Observation
                        </Button>
                      </div>
                    ) : null}

                    {findingsList.length === 0 ? (
                      <EmptyState
                        title="No findings recorded"
                        description="Attach evidence first, then record an investigator finding."
                      />
                    ) : (
                      <ul className="space-y-2 text-xs">
                        {findingsList.map((f) => (
                          <li key={f.finding_id} className="rounded border border-slate-200 p-3">
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-slate-900">{f.title}</span>
                              {f.evidential_strength ? (
                                <StatusBadge value={f.evidential_strength} />
                              ) : null}
                            </div>
                            {f.description ? (
                              <p className="mt-1 text-slate-600">{f.description}</p>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ) : null}

                {activeTab === "report" ? (
                  <div className="space-y-3">
                    {!report ? (
                      <LoadingState message="Generating investigation report..." />
                    ) : (
                      <>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                          <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                            <p className="text-slate-500">Custody Chain</p>
                            <p className="mt-1 font-semibold text-slate-900">
                              {report.custody_chain_complete ? "Complete" : "Issues Flagged"}
                            </p>
                          </div>
                          <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                            <p className="text-slate-500">Evidence Items</p>
                            <p className="mt-1 font-semibold text-slate-900">
                              {report.evidence_summary.length}
                            </p>
                          </div>
                          <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                            <p className="text-slate-500">Findings</p>
                            <p className="mt-1 font-semibold text-slate-900">
                              {report.findings.length}
                            </p>
                          </div>
                        </div>
                        <pre className="max-h-72 overflow-auto rounded bg-slate-900 p-3 text-[11px] text-slate-100">
                          {JSON.stringify(report, null, 2)}
                        </pre>
                      </>
                    )}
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
