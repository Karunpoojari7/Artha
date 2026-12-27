"use client";

import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { StatusBadge } from "@/components/StatusBadge";
import {
  analyzeTransactionAnomaly,
  AnomalyAnalysis,
  AnomalyHealth,
  FeedbackVerdict,
  formatAnomalyApiError,
  getAnomalyBaseline,
  getAnomalyDetail,
  getAnomalyHealth,
  listAnomalyHistory,
  refreshAnomalyBaseline,
  submitAnomalyFeedback,
  UserBaseline,
} from "@/lib/anomaly-api";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatPaiseToINR, formatTimestamp } from "@/lib/format";

interface TxOption {
  id: string;
  amount_minor: number;
  direction: string;
  transaction_type: string;
  counterparty?: string | null;
  occurred_at: string;
}

const CATEGORY_LABELS: Record<string, string> = {
  amount: "1. Unusual Amount",
  frequency: "2. Frequency & Burst",
  beneficiary: "3. Beneficiary Activity",
  timing: "4. Unusual Timing",
  behavioral: "5. Behavioural Shift",
  relationship: "6. Relationship & Movement",
};

export default function TransactionAnomaliesPage() {
  const { accessToken } = useAuth();
  const [health, setHealth] = useState<AnomalyHealth | null>(null);
  const [baseline, setBaseline] = useState<UserBaseline | null>(null);
  const [history, setHistory] = useState<AnomalyAnalysis[]>([]);
  const [selected, setSelected] = useState<AnomalyAnalysis | null>(null);
  const [transactions, setTransactions] = useState<TxOption[]>([]);
  const [selectedTxId, setSelectedTxId] = useState("");
  const [scope, setScope] = useState<"account" | "user">("account");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const [busyBaseline, setBusyBaseline] = useState(false);
  const [busyAnalyze, setBusyAnalyze] = useState(false);
  const [busyFeedback, setBusyFeedback] = useState(false);

  const [verdict, setVerdict] = useState<FeedbackVerdict>("expected_activity");
  const [notes, setNotes] = useState("");

  const loadAll = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [hRes, bRes, histRes, txRes] = await Promise.all([
        getAnomalyHealth(accessToken).catch(() => null),
        getAnomalyBaseline(accessToken),
        listAnomalyHistory(accessToken, 50, 0),
        apiRequest<{ items?: TxOption[] }>("/transactions?limit=30&offset=0", {
          token: accessToken,
        }).catch(() => ({ items: [] })),
      ]);
      setHealth(hRes);
      setBaseline(bRes);
      setHistory(histRes.items ?? []);
      const txList = txRes.items ?? [];
      setTransactions(txList);
      if (txList.length > 0 && !selectedTxId) {
        setSelectedTxId(txList[0].id);
      }
      if ((histRes.items ?? []).length > 0) {
        setSelected((prev) => prev ?? histRes.items[0]);
      }
    } catch (err) {
      setError(formatAnomalyApiError(err, "Failed to load Transaction Anomaly Intelligence."));
    } finally {
      setLoading(false);
    }
  }, [accessToken, selectedTxId]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadAll();
    });
  }, [loadAll]);

  const handleRefreshBaseline = async () => {
    if (!accessToken) return;
    setBusyBaseline(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const updated = await refreshAnomalyBaseline(accessToken, { window_days: 90 });
      setBaseline(updated);
      setActionMsg(
        `Baseline refreshed (${updated.baseline_status}, ${updated.sample_count} prior transactions).`
      );
    } catch (err) {
      setActionErr(formatAnomalyApiError(err, "Could not refresh behavioral baseline."));
    } finally {
      setBusyBaseline(false);
    }
  };

  const handleAnalyze = async () => {
    if (!accessToken || !selectedTxId) return;
    setBusyAnalyze(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const res = await analyzeTransactionAnomaly(accessToken, {
        transaction_id: selectedTxId,
        scope,
        refresh_baseline: true,
      });
      setSelected(res);
      setHistory((prev) => [res, ...prev.filter((item) => item.id !== res.id)]);
      const refreshedBase = await getAnomalyBaseline(accessToken).catch(() => null);
      if (refreshedBase) setBaseline(refreshedBase);
      setActionMsg(`Analysis completed: ${res.status}.`);
    } catch (err) {
      setActionErr(formatAnomalyApiError(err, "Transaction anomaly analysis failed."));
    } finally {
      setBusyAnalyze(false);
    }
  };

  const handleSelectAnalysis = async (item: AnomalyAnalysis) => {
    setSelected(item);
    if (!accessToken) return;
    try {
      const fresh = await getAnomalyDetail(accessToken, item.id);
      setSelected(fresh);
    } catch {
      // keep list item if detail fetch fails transiently
    }
  };

  const handleFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !selected) return;
    setBusyFeedback(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const fb = await submitAnomalyFeedback(accessToken, selected.id, {
        verdict,
        notes: notes.trim() || undefined,
      });
      setNotes("");
      setActionMsg(`Feedback recorded (${fb.verdict}).`);
    } catch (err) {
      setActionErr(formatAnomalyApiError(err, "Failed to submit feedback."));
    } finally {
      setBusyFeedback(false);
    }
  };

  const maxHourCount = baseline
    ? Math.max(1, ...Object.values(baseline.active_hours_histogram || { "00": 0 }))
    : 1;

  return (
    <AppShell title="Model 2 — Transaction Anomaly Intelligence" breadcrumb="Anomalies">
      <div className="mb-4 rounded-xl border border-[#3BA7F2]/30 bg-[#E8F6FF] p-4 text-xs text-[#102344]">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-semibold text-[#0B3D91]">
            <ShieldAlert className="h-4 w-4 text-[#0B3D91]" />
            <span>Behavioral Anomaly Engine (Model 2)</span>
          </div>
          {health ? (
            <span className="rounded-full border border-[#3BA7F2]/40 bg-white px-2.5 py-0.5 text-[11px] font-medium text-[#0B3D91]">
              {health.detection_mode} · {health.model_version} · {health.baseline_version}
            </span>
          ) : null}
        </div>
        <p className="mt-1.5 text-[11px] text-[#102344]/80">
          Compares authorized CONNECT transactions against personal historical baselines. Unusual
          activity is a behavioral signal for review, never confirmation of fraud; a NORMAL
          classification is not a guarantee of safety.
        </p>
      </div>

      {actionErr ? (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
          {actionErr}
        </div>
      ) : null}
      {actionMsg ? (
        <div className="mb-4 rounded-lg border border-[#7FE7D6] bg-[#E8F8F5] px-3 py-2 text-xs text-[#0E6F5C]">
          {actionMsg}
        </div>
      ) : null}

      {loading ? (
        <LoadingState message="Loading Model 2 baselines and anomaly history..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadAll()} />
      ) : (
        <div className="space-y-6">
          {/* Top Row: Behavioral Baseline & Analyze Controls */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[#102344]">
                    Personal Behavioral Baseline
                  </h2>
                  <p className="text-[11px] text-slate-500">
                    Rolling {baseline?.window_days ?? 90}-day causal profile across active accounts
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {baseline ? <StatusBadge value={baseline.baseline_status} /> : null}
                  <button
                    type="button"
                    onClick={() => void handleRefreshBaseline()}
                    disabled={busyBaseline}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3D91] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#093175] disabled:opacity-60"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${busyBaseline ? "animate-spin" : ""}`} />
                    {busyBaseline ? "Refreshing..." : "Refresh Baseline"}
                  </button>
                </div>
              </div>

              {baseline ? (
                <div className="mt-4 space-y-4">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-lg bg-[#E8F6FF]/60 p-3">
                      <p className="text-[11px] text-slate-600">Samples</p>
                      <p className="text-base font-bold text-[#0B3D91]">
                        {baseline.sample_count}
                      </p>
                    </div>
                    <div className="rounded-lg bg-[#E8F6FF]/60 p-3">
                      <p className="text-[11px] text-slate-600">Median Spend</p>
                      <p className="text-base font-bold text-[#102344]">
                        {formatPaiseToINR(baseline.median_amount_minor)}
                      </p>
                    </div>
                    <div className="rounded-lg bg-[#E8F6FF]/60 p-3">
                      <p className="text-[11px] text-slate-600">P90 Threshold</p>
                      <p className="text-base font-bold text-[#102344]">
                        {formatPaiseToINR(baseline.p90_amount_minor)}
                      </p>
                    </div>
                    <div className="rounded-lg bg-[#E8F6FF]/60 p-3">
                      <p className="text-[11px] text-slate-600">Known Beneficiaries</p>
                      <p className="text-base font-bold text-[#102344]">
                        {baseline.known_counterparties_count}
                      </p>
                    </div>
                  </div>

                  {baseline.baseline_status === "INSUFFICIENT_DATA" ? (
                    <div className="rounded-lg border border-[#3BA7F2]/40 bg-[#E8F6FF] p-3 text-xs text-[#0B3D91]">
                      At least 5 prior transactions are required before personal anomaly scoring is
                      enabled. Existing transactions remain visible without fabricated scores.
                    </div>
                  ) : null}

                  <div>
                    <p className="mb-1.5 text-[11px] font-medium text-slate-600">
                      Active IST Hours Distribution
                    </p>
                    <div className="flex h-12 items-end gap-1 rounded-lg border border-slate-100 bg-slate-50 px-2 py-1.5">
                      {Array.from({ length: 24 }, (_, hr) => {
                        const key = String(hr).padStart(2, "0");
                        const count = baseline.active_hours_histogram?.[key] ?? 0;
                        const pct = Math.max(8, Math.round((count / maxHourCount) * 100));
                        return (
                          <div
                            key={key}
                            title={`${key}:00 IST — ${count} tx(s)`}
                            className="flex-1 rounded-t bg-[#3BA7F2]/80"
                            style={{ height: `${count === 0 ? 4 : pct}%`, opacity: count === 0 ? 0.25 : 1 }}
                          />
                        );
                      })}
                    </div>
                  </div>
                </div>
              ) : null}
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-5">
              <h2 className="text-sm font-semibold text-[#102344]">Analyze Transaction</h2>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Run Model 2 behavioral deviation check on an authorized CONNECT transaction.
              </p>

              {transactions.length === 0 ? (
                <div className="mt-4">
                  <EmptyState
                    title="No CONNECT transactions"
                    description="Ingest or generate synthetic transactions in CONNECT first."
                  />
                </div>
              ) : (
                <div className="mt-4 space-y-3 text-xs">
                  <div>
                    <label className="mb-1 block font-medium text-[#102344]">Transaction</label>
                    <select
                      value={selectedTxId}
                      onChange={(e) => setSelectedTxId(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs text-[#102344]"
                    >
                      {transactions.map((tx) => (
                        <option key={tx.id} value={tx.id}>
                          {formatPaiseToINR(tx.amount_minor)} · {tx.direction.toUpperCase()} ·{" "}
                          {tx.transaction_type} · {tx.counterparty || tx.id.slice(0, 8)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block font-medium text-[#102344]">Baseline Scope</label>
                    <div className="flex gap-2">
                      {(["account", "user"] as const).map((s) => (
                        <button
                          key={s}
                          type="button"
                          onClick={() => setScope(s)}
                          className={`flex-1 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                            scope === s
                              ? "border-[#0B3D91] bg-[#E8F6FF] text-[#0B3D91]"
                              : "border-slate-200 bg-white text-slate-600"
                          }`}
                        >
                          {s === "account" ? "Account-Specific" : "User-Wide"}
                        </button>
                      ))}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleAnalyze()}
                    disabled={busyAnalyze || !selectedTxId}
                    className="w-full rounded-lg bg-[#0B3D91] px-4 py-2 text-xs font-semibold text-white hover:bg-[#093175] disabled:opacity-60"
                  >
                    {busyAnalyze ? "Analyzing..." : "Analyze Behavioral Anomaly"}
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* Bottom Row: History & Detail Investigation */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-5">
              <h2 className="mb-3 text-sm font-semibold text-[#102344]">
                Anomaly History ({history.length})
              </h2>
              {history.length === 0 ? (
                <EmptyState
                  title="No anomaly analyses yet"
                  description="Select a transaction above and run an analysis."
                />
              ) : (
                <div className="max-h-[540px] space-y-2 overflow-y-auto pr-1">
                  {history.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => void handleSelectAnalysis(item)}
                      className={`w-full rounded-lg border p-3 text-left transition ${
                        selected?.id === item.id
                          ? "border-[#3BA7F2] bg-[#E8F6FF]/70"
                          : "border-slate-200 bg-white hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <StatusBadge value={item.status} />
                        <span className="text-xs font-bold tabular-nums text-[#102344]">
                          {item.anomaly_score !== null ? `${item.anomaly_score}/100` : "—"}
                        </span>
                      </div>
                      <p className="mt-1.5 line-clamp-2 text-[11px] text-slate-700">
                        {item.summary_explanation}
                      </p>
                      <p className="mt-1 text-[10px] text-slate-400">
                        {formatTimestamp(item.created_at)} · Baseline {item.baseline_quality}
                      </p>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-7">
              {!selected ? (
                <EmptyState
                  title="Select an analysis"
                  description="Inspect six-category behavioral evidence, limitations, and submit audited feedback."
                />
              ) : (
                <div className="space-y-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                    <div>
                      <h2 className="text-sm font-semibold text-[#102344]">
                        Anomaly Detail & Evidence
                      </h2>
                      <p className="font-mono text-[11px] text-slate-500">
                        Analysis {selected.id.slice(0, 12)} · Tx {selected.transaction_id.slice(0, 12)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge value={selected.status} />
                      <span className="rounded-md bg-[#E8F6FF] px-2.5 py-1 font-bold text-[#0B3D91]">
                        {selected.anomaly_score !== null
                          ? `Index ${selected.anomaly_score}/100`
                          : "No Score"}
                      </span>
                    </div>
                  </div>

                  <p className="rounded-lg bg-slate-50 p-3 text-xs text-[#102344]">
                    {selected.summary_explanation}
                  </p>

                  <div>
                    <h3 className="mb-2 text-xs font-semibold text-[#102344]">
                      Detected Behavioral Indicators ({selected.indicators.length})
                    </h3>
                    {selected.indicators.length === 0 ? (
                      <p className="rounded-lg border border-slate-100 p-3 text-[11px] text-slate-500">
                        No behavioral deviation indicators triggered for this analysis.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {selected.indicators.map((ind) => (
                          <div
                            key={ind.id}
                            className="rounded-lg border border-slate-200 p-3"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-[#0B3D91]">
                                {CATEGORY_LABELS[ind.category] ?? ind.category} · {ind.indicator_code}
                              </span>
                              <div className="flex items-center gap-1.5">
                                <StatusBadge value={ind.severity} />
                                <span className="text-[11px] font-medium text-slate-500">
                                  +{ind.weight}
                                </span>
                              </div>
                            </div>
                            <p className="mt-1 font-medium text-[#102344]">{ind.title}</p>
                            <p className="mt-0.5 text-[11px] text-slate-600">{ind.explanation}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {selected.limitations.length > 0 ? (
                    <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-3">
                      <p className="font-semibold text-amber-900">Limitations & Context</p>
                      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px] text-amber-900/90">
                        {selected.limitations.map((lim, idx) => (
                          <li key={idx}>{lim}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  <form
                    onSubmit={(e) => void handleFeedback(e)}
                    className="space-y-2.5 border-t border-slate-100 pt-3"
                  >
                    <h3 className="text-xs font-semibold text-[#102344]">
                      Submit Audited Analyst / User Feedback
                    </h3>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                      {(
                        [
                          ["expected_activity", "Expected Activity"],
                          ["suspicious", "Suspicious"],
                          ["incorrect_context", "Incorrect Context"],
                        ] as const
                      ).map(([val, label]) => (
                        <button
                          key={val}
                          type="button"
                          onClick={() => setVerdict(val)}
                          className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-medium ${
                            verdict === val
                              ? "border-[#0B3D91] bg-[#E8F6FF] text-[#0B3D91]"
                              : "border-slate-200 text-slate-600"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                    <input
                      type="text"
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      maxLength={1000}
                      placeholder="Optional context note (audited, never auto-tunes rules)..."
                      className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      disabled={busyFeedback}
                      className="rounded-lg bg-[#0B3D91] px-4 py-1.5 text-xs font-medium text-white hover:bg-[#093175] disabled:opacity-60"
                    >
                      {busyFeedback ? "Submitting..." : "Submit Feedback"}
                    </button>
                  </form>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
