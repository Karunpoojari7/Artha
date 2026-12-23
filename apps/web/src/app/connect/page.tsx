"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";

interface ConnectionItem {
  id: string;
  provider_id: string;
  display_name: string;
  status: string;
  created_at: string;
}

interface ConsentItem {
  id: string;
  connection_id: string;
  provider_id: string;
  purpose: string;
  status: string;
  expires_at?: string;
}

export default function ConnectPage() {
  const { accessToken } = useAuth();
  const [connections, setConnections] = useState<ConnectionItem[]>([]);
  const [consents, setConsents] = useState<ConsentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const [connName, setConnName] = useState("Demo Synthetic UPI Account");
  const [providerId, setProviderId] = useState("demo_synthetic");
  const [selectedConnId, setSelectedConnId] = useState("");
  const [selectedConsentId, setSelectedConsentId] = useState("");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [previewRows, setPreviewRows] = useState<Array<Record<string, unknown>>>([]);

  const loadConnect = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [cRes, coRes] = await Promise.all([
        apiRequest<{ items?: ConnectionItem[] } | ConnectionItem[]>(
          "/connections",
          { token: accessToken }
        ),
        apiRequest<{ items?: ConsentItem[] } | ConsentItem[]>("/consents", {
          token: accessToken,
        }),
      ]);
      const cList = Array.isArray(cRes) ? cRes : (cRes.items ?? []);
      const coList = Array.isArray(coRes) ? coRes : (coRes.items ?? []);
      setConnections(cList);
      setConsents(coList);
      if (cList.length > 0 && !selectedConnId) setSelectedConnId(cList[0].id);
      if (coList.length > 0 && !selectedConsentId) setSelectedConsentId(coList[0].id);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load CONNECT workspace."
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken, selectedConnId, selectedConsentId]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadConnect();
    });
  }, [loadConnect]);

  const createConnection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !connName.trim()) return;
    setMsg(null);
    try {
      const conn = await apiRequest<ConnectionItem>("/connections", {
        method: "POST",
        token: accessToken,
        body: { provider_id: providerId, display_name: connName.trim() },
      });
      setSelectedConnId(conn.id);
      await loadConnect();
      setMsg(`Created synthetic connection '${conn.display_name}'.`);
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Connection failed.");
    }
  };

  const grantConsent = async (conn: ConnectionItem) => {
    if (!accessToken) return;
    setMsg(null);
    try {
      const consent = await apiRequest<ConsentItem>("/consents", {
        method: "POST",
        token: accessToken,
        body: {
          provider_id: conn.provider_id,
          connection_id: conn.id,
          purpose: "Fraud analysis and transaction ingestion",
          scope: { transactions: "ingest" },
        },
      });
      setSelectedConsentId(consent.id);
      await loadConnect();
      setMsg("Ingest consent granted.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Consent creation failed.");
    }
  };

  const revokeConsent = async (id: string) => {
    if (!accessToken) return;
    try {
      await apiRequest(`/consents/${id}/revoke`, {
        method: "POST",
        token: accessToken,
      });
      await loadConnect();
      setMsg("Consent revoked immediately.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Revocation failed.");
    }
  };

  const generateSynthetic = async () => {
    if (!accessToken || !selectedConnId || !selectedConsentId) return;
    setMsg(null);
    try {
      await apiRequest("/transactions/synthetic", {
        method: "POST",
        token: accessToken,
        body: {
          connection_id: selectedConnId,
          consent_id: selectedConsentId,
          count: 15,
          include_suspicious_patterns: true,
          seed: 42,
        },
      });
      setMsg("Generated 15 synthetic Indian UPI/banking transactions.");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Generation failed.");
    }
  };

  const handleCsvImport = async (commit: boolean) => {
    if (!accessToken || !selectedConnId || !selectedConsentId || !csvFile) return;
    setMsg(null);
    const form = new FormData();
    form.append("connection_id", selectedConnId);
    form.append("consent_id", selectedConsentId);
    form.append("commit", String(commit));
    form.append("file", csvFile);
    try {
      const res = await apiRequest<{
        preview_rows?: Array<Record<string, unknown>>;
        batch?: { status?: string; imported_count?: number };
      }>("/transactions/import", {
        method: "POST",
        token: accessToken,
        body: form,
      });
      setPreviewRows(res.preview_rows ?? []);
      setMsg(
        commit
          ? `CSV import committed (${res.batch?.imported_count ?? 0} rows).`
          : `CSV preview loaded (${(res.preview_rows ?? []).length} rows).`
      );
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "CSV import failed.");
    }
  };

  return (
    <AppShell title="CONNECT Data & Consent" breadcrumb="CONNECT">
      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4 text-xs text-slate-600">
        Only authorized synthetic/demo connections and CSV statement uploads are
        supported in this environment. Live bank aggregation requires explicit
        regulatory integration.
      </div>

      {msg ? (
        <div className="mb-4 rounded border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
          {msg}
        </div>
      ) : null}

      {loading ? (
        <LoadingState message="Loading connections and consents..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadConnect()} />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Connections */}
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900">
                Financial Connections ({connections.length})
              </h2>
              <form
                onSubmit={(e) => void createConnection(e)}
                className="mt-3 flex flex-wrap gap-2"
              >
                <input
                  type="text"
                  value={connName}
                  onChange={(e) => setConnName(e.target.value)}
                  className="min-w-44 flex-1 rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                />
                <select
                  value={providerId}
                  onChange={(e) => setProviderId(e.target.value)}
                  className="rounded border border-slate-300 px-2 py-1.5 text-xs"
                >
                  <option value="demo_synthetic">demo_synthetic</option>
                  <option value="csv_statement">csv_statement</option>
                </select>
                <button
                  type="submit"
                  className="rounded bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800"
                >
                  Add Connection
                </button>
              </form>

              <ul className="mt-4 space-y-2 text-xs">
                {connections.length === 0 ? (
                  <EmptyState title="No connections yet" />
                ) : (
                  connections.map((c) => (
                    <li
                      key={c.id}
                      className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 p-2.5"
                    >
                      <div>
                        <p className="font-medium text-slate-900">
                          {c.display_name}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          {c.provider_id} &middot; {formatTimestamp(c.created_at)}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={c.status} />
                        <button
                          type="button"
                          onClick={() => void grantConsent(c)}
                          className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                        >
                          Grant Ingest Consent
                        </button>
                      </div>
                    </li>
                  ))
                )}
              </ul>
            </section>

            {/* Consents */}
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900">
                Data Consents ({consents.length})
              </h2>
              <ul className="mt-4 space-y-2 text-xs">
                {consents.length === 0 ? (
                  <EmptyState
                    title="No consents granted"
                    description="Grant an ingest consent on a connection before importing CSVs."
                  />
                ) : (
                  consents.map((co) => (
                    <li
                      key={co.id}
                      className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 p-2.5"
                    >
                      <div>
                        <p className="font-medium text-slate-900">
                          {co.purpose}
                        </p>
                        <p className="font-mono text-[11px] text-slate-500">
                          {co.id.slice(0, 12)}...
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={co.status} />
                        {co.status.toUpperCase() === "ACTIVE" ? (
                          <button
                            type="button"
                            onClick={() => void revokeConsent(co.id)}
                            className="rounded border border-red-200 bg-white px-2 py-1 text-[11px] font-medium text-red-700 hover:bg-red-50"
                          >
                            Revoke
                          </button>
                        ) : null}
                      </div>
                    </li>
                  ))
                )}
              </ul>
            </section>
          </div>

          {/* CSV Import & Synthetic Data */}
          <section className="rounded-lg border border-slate-200 bg-white p-5 text-xs">
            <h2 className="text-sm font-semibold text-slate-900">
              CSV Statement Import &amp; Synthetic Data Generator
            </h2>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <select
                value={selectedConnId}
                onChange={(e) => setSelectedConnId(e.target.value)}
                aria-label="Select Connection"
                className="rounded border border-slate-300 px-2.5 py-1.5"
              >
                <option value="">Select Connection...</option>
                {connections.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.display_name} ({c.status})
                  </option>
                ))}
              </select>
              <select
                value={selectedConsentId}
                onChange={(e) => setSelectedConsentId(e.target.value)}
                aria-label="Select Consent"
                className="rounded border border-slate-300 px-2.5 py-1.5"
              >
                <option value="">Select Consent...</option>
                {consents.map((co) => (
                  <option key={co.id} value={co.id}>
                    {co.purpose} ({co.status})
                  </option>
                ))}
              </select>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-3">
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)}
              />
              <button
                type="button"
                disabled={!csvFile || !selectedConnId || !selectedConsentId}
                onClick={() => void handleCsvImport(false)}
                className="rounded border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Preview CSV
              </button>
              <button
                type="button"
                disabled={!csvFile || !selectedConnId || !selectedConsentId}
                onClick={() => void handleCsvImport(true)}
                className="rounded bg-blue-700 px-3 py-1.5 font-medium text-white hover:bg-blue-800 disabled:opacity-50"
              >
                Confirm Import
              </button>
              <button
                type="button"
                disabled={!selectedConnId || !selectedConsentId}
                onClick={() => void generateSynthetic()}
                className="rounded bg-slate-800 px-3 py-1.5 font-medium text-white hover:bg-slate-900 disabled:opacity-50"
              >
                Generate 15 Synthetic Transactions
              </button>
            </div>

            {previewRows.length > 0 ? (
              <pre className="mt-4 max-h-48 overflow-auto rounded bg-slate-900 p-3 text-[11px] text-slate-100">
                {JSON.stringify(previewRows.slice(0, 10), null, 2)}
              </pre>
            ) : null}
          </section>
        </div>
      )}
    </AppShell>
  );
}
