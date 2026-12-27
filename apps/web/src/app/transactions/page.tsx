"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import {
  analyzeTransactionAnomaly,
  formatAnomalyApiError,
} from "@/lib/anomaly-api";
import {
  InvestigationContextBar,
  useCaseQueryContext,
} from "@/components/InvestigationContextBar";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";
import { formatPaiseToINR, formatTimestamp } from "@/lib/format";

interface TransactionItem {
  id: string;
  connection_id: string;
  occurred_at: string;
  amount_minor: number;
  currency: string;
  direction: string;
  transaction_type: string;
  counterparty_name?: string | null;
  counterparty_upi_id?: string | null;
  merchant_name?: string | null;
  upi_reference?: string | null;
  source_provider?: string | null;
}

export default function TransactionsPage() {
  const { accessToken } = useAuth();
  const { caseId: queryCaseId } = useCaseQueryContext();
  const [items, setItems] = useState<TransactionItem[]>([]);
  const [selected, setSelected] = useState<TransactionItem | null>(null);
  const [directionFilter, setDirectionFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [assessResult, setAssessResult] = useState<string | null>(null);
  const [anomalyResult, setAnomalyResult] = useState<string | null>(null);
  const [relatedIntel, setRelatedIntel] = useState<string | null>(null);

  const inspectTransactionContext = async (tx: TransactionItem) => {
    setSelected(tx);
    setAssessResult(null);
    setAnomalyResult(null);
    setRelatedIntel(null);
    if (!accessToken) return;
    try {
      const ctx = await apiRequest<{
        matched_indicators?: number;
        summary?: string;
      }>(`/intel/transactions/${tx.id}`, { token: accessToken }).catch(() => null);
      if (ctx?.summary) {
        setRelatedIntel(ctx.summary);
      }
    } catch {
      // keep transaction detail non-blocking
    }
  };

  const loadTransactions = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ limit: "50", offset: "0" });
      if (directionFilter) params.set("direction", directionFilter);
      const res = await apiRequest<{ items?: TransactionItem[] }>(
        `/transactions?${params.toString()}`,
        { token: accessToken }
      );
      setItems(res.items ?? []);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load transactions."
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken, directionFilter]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadTransactions();
    });
  }, [loadTransactions]);

  const triggerAssessment = async (txId: string) => {
    if (!accessToken) return;
    setAssessResult(null);
    try {
      const res = await apiRequest<{
        id: string;
        score: number;
        risk_level: string;
        score_type: string;
      }>("/risk/assess", {
        method: "POST",
        token: accessToken,
        body: { transaction_id: txId },
      });
      setAssessResult(
        `Assessment ${res.id.slice(0, 8)}...: Score ${res.score} (${res.risk_level}, ${res.score_type})`
      );
    } catch (err) {
      setAssessResult(
        err instanceof ApiError ? err.message : "Assessment failed."
      );
    }
  };

  const triggerModel2Anomaly = async (txId: string) => {
    if (!accessToken) return;
    setAnomalyResult(null);
    try {
      const res = await analyzeTransactionAnomaly(accessToken, {
        transaction_id: txId,
        scope: "account",
      });
      const scoreLabel =
        res.anomaly_score !== null ? `${res.anomaly_score}/100` : "No score";
      setAnomalyResult(
        `Model 2: ${res.status} (${scoreLabel}, baseline ${res.baseline_quality}) — ${res.summary_explanation}`
      );
    } catch (err) {
      setAnomalyResult(formatAnomalyApiError(err, "Model 2 analysis failed."));
    }
  };

  const filtered = items.filter((tx) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      tx.id.toLowerCase().includes(q) ||
      (tx.counterparty_name ?? "").toLowerCase().includes(q) ||
      (tx.counterparty_upi_id ?? "").toLowerCase().includes(q) ||
      (tx.merchant_name ?? "").toLowerCase().includes(q) ||
      (tx.upi_reference ?? "").toLowerCase().includes(q)
    );
  });

  return (
    <AppShell title="Financial Transaction Explorer" breadcrumb="Transactions">
      <InvestigationContextBar activeStep="transactions" caseId={queryCaseId} />
      <div className="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <input
          type="search"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Search counterparty, UPI ID, merchant, or reference..."
          className="min-w-60 flex-1 rounded-md border border-slate-300 px-3 py-1.5 text-xs"
        />
        <select
          value={directionFilter}
          onChange={(e) => setDirectionFilter(e.target.value)}
          aria-label="Filter by direction"
          className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
        >
          <option value="">All Directions</option>
          <option value="DEBIT">DEBIT</option>
          <option value="CREDIT">CREDIT</option>
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading authorized transactions..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadTransactions()} />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-8">
            {filtered.length === 0 ? (
              <EmptyState
                title="No transactions found"
                description="Import a synthetic CSV statement or generate synthetic transactions in CONNECT."
              />
            ) : (
              <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-3 py-2.5 font-medium">Timestamp</th>
                      <th className="px-3 py-2.5 font-medium">Counterparty / Merchant</th>
                      <th className="px-3 py-2.5 font-medium">Type</th>
                      <th className="px-3 py-2.5 font-medium">Direction</th>
                      <th className="px-3 py-2.5 text-right font-medium">Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filtered.map((tx) => (
                      <tr
                        key={tx.id}
                        onClick={() => void inspectTransactionContext(tx)}
                        className={`cursor-pointer hover:bg-slate-50 ${
                          selected?.id === tx.id ? "bg-blue-50/50" : ""
                        }`}
                      >
                        <td className="px-3 py-2.5 text-slate-600">
                          {formatTimestamp(tx.occurred_at)}
                        </td>
                        <td className="px-3 py-2.5">
                          <p className="font-medium text-slate-900">
                            {tx.counterparty_name || tx.merchant_name || "Unknown"}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            {tx.counterparty_upi_id || tx.upi_reference || tx.id.slice(0, 12)}
                          </p>
                        </td>
                        <td className="px-3 py-2.5 text-slate-700">
                          {tx.transaction_type}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge value={tx.direction} />
                        </td>
                        <td className="px-3 py-2.5 text-right font-semibold tabular-nums text-slate-900">
                          {formatPaiseToINR(tx.amount_minor)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="lg:col-span-4">
            {!selected ? (
              <EmptyState
                title="Select a transaction"
                description="Inspect normalized paise details, source provider, or run a SENTINEL risk assessment."
              />
            ) : (
              <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 text-xs">
                <h2 className="text-sm font-semibold text-slate-900">
                  Transaction Detail
                </h2>
                <dl className="space-y-2 border-t border-slate-100 pt-3">
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Amount (INR)</dt>
                    <dd className="font-semibold tabular-nums text-slate-900">
                      {formatPaiseToINR(selected.amount_minor)}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Minor Units (Paise)</dt>
                    <dd className="font-mono text-slate-700">
                      {selected.amount_minor}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Direction</dt>
                    <dd>
                      <StatusBadge value={selected.direction} />
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Source Provider</dt>
                    <dd className="text-slate-700">
                      {selected.source_provider ?? "—"}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500">UPI / Reference</dt>
                    <dd className="font-mono text-[11px] text-slate-700">
                      {selected.upi_reference ?? "—"}
                    </dd>
                  </div>
                </dl>

                <button
                  type="button"
                  onClick={() => void triggerAssessment(selected.id)}
                  className="mt-2 w-full rounded-md bg-blue-700 px-3 py-2 text-xs font-medium text-white hover:bg-blue-800"
                >
                  Run SENTINEL Risk Assessment
                </button>

                <button
                  type="button"
                  onClick={() => void triggerModel2Anomaly(selected.id)}
                  className="w-full rounded-md border border-[#0B3D91] bg-[#E8F6FF] px-3 py-2 text-xs font-medium text-[#0B3D91] hover:bg-[#DCE9F8]"
                >
                  Run Model 2 Anomaly Check
                </button>

                {assessResult ? (
                  <div className="rounded border border-blue-200 bg-blue-50 p-2.5 text-xs text-blue-900">
                    {assessResult}
                  </div>
                ) : null}

                {anomalyResult ? (
                  <div className="space-y-1.5 rounded border border-[#3BA7F2]/40 bg-[#E8F6FF] p-2.5 text-xs text-[#102344]">
                    <p>{anomalyResult}</p>
                    <Link
                      href="/anomalies"
                      className="inline-block font-semibold text-[#0B3D91] underline"
                    >
                      Open Transaction Anomalies Workspace
                    </Link>
                  </div>
                ) : null}

                {relatedIntel ? (
                  <div className="rounded border border-slate-200 bg-slate-50 p-2.5 text-[11px] text-slate-700">
                    <strong className="text-slate-900">INTEL Context (Inferred):</strong>{" "}
                    {relatedIntel}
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
