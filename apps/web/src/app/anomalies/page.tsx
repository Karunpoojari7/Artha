"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  ArrowRight,
  Clock,
  FileSearch,
  Layers,
  MessageSquare,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { StatusBadge } from "@/components/StatusBadge";
import {
  analyzeTransactionAnomaly,
  AnomalyAnalysis,
  AnomalyCategory,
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

type ViewId =
  | "overview"
  | "investigation"
  | "profile"
  | "six_factors"
  | "timeline"
  | "recommendations"
  | "feedback";

const VIEWS: Array<{ id: ViewId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "overview", label: "Intelligence Overview", icon: Activity },
  { id: "investigation", label: "Transaction Investigation", icon: FileSearch },
  { id: "profile", label: "Behavioural Profile", icon: UserCheck },
  { id: "six_factors", label: "Six-Factor Analysis", icon: Layers },
  { id: "timeline", label: "Transaction Timeline", icon: Clock },
  { id: "recommendations", label: "Risk & Recommendations", icon: ShieldCheck },
  { id: "feedback", label: "Feedback Centre", icon: MessageSquare },
];

const SIX_FACTORS: Array<{ key: AnomalyCategory; title: string; desc: string }> = [
  { key: "amount", title: "1. Unusual Amount", desc: "Deviation from personal median, MAD, and P90." },
  { key: "frequency", title: "2. Frequency & Burst", desc: "15m/1h burst clustering and 24h velocity spikes." },
  { key: "beneficiary", title: "3. Beneficiary Activity", desc: "First-seen recipients and 24h repeat new transfers." },
  { key: "timing", title: "4. Unusual Timing", desc: "Late-night IST or outside personal active hours." },
  { key: "behavioral", title: "5. Behavioural Shift", desc: "Unseen or atypical payment channels vs. baseline." },
  { key: "relationship", title: "6. Relationship & Movement", desc: "Rapid pass-through inflows/debits and fan-out." },
];

export default function TransactionAnomaliesPage() {
  const { accessToken } = useAuth();
  const [activeView, setActiveView] = useState<ViewId>("overview");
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
  const [submittedFeedback, setSubmittedFeedback] = useState<
    Array<{ id: string; analysisId: string; verdict: string; createdAt: string }>
  >([]);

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
      const items = histRes.items ?? [];
      setHistory(items);
      const txList = txRes.items ?? [];
      setTransactions(txList);
      if (txList.length > 0 && !selectedTxId) {
        setSelectedTxId(txList[0].id);
      }
      if (items.length > 0) {
        setSelected((prev) => prev ?? items[0]);
      }
    } catch (err) {
      setError(formatAnomalyApiError(err, "Failed to load Transaction Intelligence."));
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

  const handleAnalyze = async (txIdOverride?: string) => {
    const targetId = txIdOverride ?? selectedTxId;
    if (!accessToken || !targetId) return;
    setBusyAnalyze(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const res = await analyzeTransactionAnomaly(accessToken, {
        transaction_id: targetId,
        scope,
        refresh_baseline: true,
      });
      setSelected(res);
      setHistory((prev) => [res, ...prev.filter((item) => item.id !== res.id)]);
      const refreshedBase = await getAnomalyBaseline(accessToken).catch(() => null);
      if (refreshedBase) setBaseline(refreshedBase);
      setActionMsg(`Analysis completed: ${res.status}.`);
      setActiveView("investigation");
    } catch (err) {
      setActionErr(formatAnomalyApiError(err, "Transaction anomaly analysis failed."));
    } finally {
      setBusyAnalyze(false);
    }
  };

  const handleSelectAnalysis = async (item: AnomalyAnalysis, targetView?: ViewId) => {
    setSelected(item);
    if (targetView) setActiveView(targetView);
    if (!accessToken) return;
    try {
      const fresh = await getAnomalyDetail(accessToken, item.id);
      setSelected(fresh);
    } catch {
      // retain summary item on transient detail failure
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
      setSubmittedFeedback((prev) => [
        { id: fb.id, analysisId: fb.analysis_id, verdict: fb.verdict, createdAt: fb.created_at },
        ...prev,
      ]);
      setNotes("");
      setActionMsg(`Audited feedback recorded (${fb.verdict}).`);
    } catch (err) {
      setActionErr(formatAnomalyApiError(err, "Failed to submit feedback."));
    } finally {
      setBusyFeedback(false);
    }
  };

  const anomalousCount = useMemo(
    () =>
      history.filter((h) => h.status === "ANOMALOUS" || h.status === "HIGHLY_ANOMALOUS").length,
    [history]
  );

  const maxHourCount = baseline
    ? Math.max(1, ...Object.values(baseline.active_hours_histogram || { "00": 0 }))
    : 1;

  return (
    <AppShell title="Model 2 — Transaction Intelligence" breadcrumb="Anomalies">
      {/* Ocean Breeze Guardrail Banner */}
      <div className="mb-4 rounded-xl border border-[#3BA7F2]/30 bg-[#E8F6FF] p-4 text-xs text-[#102344]">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-semibold text-[#0B3D91]">
            <ShieldAlert className="h-4 w-4 text-[#0B3D91]" />
            <span>ARTHA Transaction Intelligence (Model 2)</span>
          </div>
          {health ? (
            <span className="rounded-full border border-[#3BA7F2]/40 bg-white px-2.5 py-0.5 text-[11px] font-medium text-[#0B3D91]">
              {health.detection_mode} · {health.model_version} · {health.baseline_version}
            </span>
          ) : null}
        </div>
        <p className="mt-1.5 text-[11px] text-[#102344]/85">
          Identifies behavioral deviations against personal historical patterns. Anomaly indices are
          not fraud probabilities, unusual activity is never confirmed fraud, and a NORMAL
          classification is not a guarantee of safety.
        </p>
      </div>

      {/* 7-View Navigation Strip */}
      <div className="mb-5 flex flex-wrap gap-1.5 rounded-xl border border-slate-200 bg-white p-2">
        {VIEWS.map((v) => {
          const Icon = v.icon;
          const active = activeView === v.id;
          return (
            <button
              key={v.id}
              type="button"
              onClick={() => setActiveView(v.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? "bg-[#0B3D91] text-white shadow-xs"
                  : "text-[#102344] hover:bg-[#E8F6FF]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{v.label}</span>
            </button>
          );
        })}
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
        <LoadingState message="Loading Transaction Intelligence baselines and history..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadAll()} />
      ) : (
        <div className="space-y-6">
          {/* VIEW 1: INTELLIGENCE OVERVIEW */}
          {activeView === "overview" ? (
            <div className="space-y-6">
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-[#0B3D91]">
                  Detection Pipeline
                </p>
                <div className="flex flex-wrap items-center gap-2 text-xs text-[#102344]">
                  {[
                    "1. Ingest (CONNECT)",
                    "2. Build Baseline",
                    "3. Analyse 6 Factors",
                    "4. Explain & Act",
                  ].map((step, i) => (
                    <React.Fragment key={step}>
                      <span className="rounded-lg border border-[#3BA7F2]/30 bg-[#E8F6FF] px-3 py-1.5 font-medium text-[#0B3D91]">
                        {step}
                      </span>
                      {i < 3 ? <ArrowRight className="h-3.5 w-3.5 text-[#3BA7F2]" /> : null}
                    </React.Fragment>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <div className="rounded-xl border border-slate-200 bg-white p-4">
                  <p className="text-[11px] text-slate-500">Total Analyses</p>
                  <p className="mt-1 text-xl font-bold text-[#102344]">{history.length}</p>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-4">
                  <p className="text-[11px] text-slate-500">Anomalous / High</p>
                  <p className="mt-1 text-xl font-bold text-[#0B3D91]">{anomalousCount}</p>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-4">
                  <p className="text-[11px] text-slate-500">Baseline Quality</p>
                  <div className="mt-1.5">
                    {baseline ? <StatusBadge value={baseline.baseline_status} /> : "—"}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-4">
                  <p className="text-[11px] text-slate-500">Personal Median</p>
                  <p className="mt-1 text-xl font-bold text-[#102344]">
                    {baseline ? formatPaiseToINR(baseline.median_amount_minor) : "—"}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-5">
                  <h2 className="text-sm font-semibold text-[#102344]">Run Transaction Check</h2>
                  {transactions.length === 0 ? (
                    <div className="mt-3">
                      <EmptyState
                        title="No CONNECT transactions"
                        description="Ingest or generate synthetic transactions in CONNECT first."
                      />
                    </div>
                  ) : (
                    <div className="mt-3 space-y-3 text-xs">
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
                      <div className="flex gap-2">
                        {(["account", "user"] as const).map((s) => (
                          <button
                            key={s}
                            type="button"
                            onClick={() => setScope(s)}
                            className={`flex-1 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                              scope === s
                                ? "border-[#0B3D91] bg-[#E8F6FF] text-[#0B3D91]"
                                : "border-slate-200 text-slate-600"
                            }`}
                          >
                            {s === "account" ? "Account Scope" : "User-Wide Scope"}
                          </button>
                        ))}
                      </div>
                      <button
                        type="button"
                        onClick={() => void handleAnalyze()}
                        disabled={busyAnalyze || !selectedTxId}
                        className="w-full rounded-lg bg-[#0B3D91] px-4 py-2 text-xs font-semibold text-white hover:bg-[#093175] disabled:opacity-60"
                      >
                        {busyAnalyze ? "Analysing..." : "Analyse Behavioural Anomaly"}
                      </button>
                    </div>
                  )}
                </div>

                <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-7">
                  <h2 className="mb-3 text-sm font-semibold text-[#102344]">Recent Analyses</h2>
                  {history.length === 0 ? (
                    <EmptyState
                      title="No analyses yet"
                      description="Run a check on the left to inspect results."
                    />
                  ) : (
                    <div className="space-y-2">
                      {history.slice(0, 5).map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => void handleSelectAnalysis(item, "investigation")}
                          className="flex w-full items-center justify-between rounded-lg border border-slate-200 p-3 text-left hover:bg-[#E8F6FF]/50"
                        >
                          <div className="min-w-0 pr-3">
                            <div className="flex items-center gap-2">
                              <StatusBadge value={item.status} />
                              <span className="text-[11px] text-slate-500">
                                {formatTimestamp(item.created_at)}
                              </span>
                            </div>
                            <p className="mt-1 truncate text-xs text-[#102344]">
                              {item.summary_explanation}
                            </p>
                          </div>
                          <span className="shrink-0 text-xs font-bold text-[#0B3D91]">
                            {item.anomaly_score !== null ? `${item.anomaly_score}/100` : "—"}
                          </span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ) : null}

          {/* VIEW 2: TRANSACTION INVESTIGATION */}
          {activeView === "investigation" ? (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-4">
                <h2 className="mb-3 text-sm font-semibold text-[#102344]">
                  Analyses ({history.length})
                </h2>
                {history.length === 0 ? (
                  <EmptyState title="No analyses" description="Run an analysis from Overview." />
                ) : (
                  <div className="max-h-[520px] space-y-2 overflow-y-auto pr-1">
                    {history.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => void handleSelectAnalysis(item)}
                        className={`w-full rounded-lg border p-3 text-left ${
                          selected?.id === item.id
                            ? "border-[#3BA7F2] bg-[#E8F6FF]/70"
                            : "border-slate-200 hover:bg-slate-50"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <StatusBadge value={item.status} />
                          <span className="text-xs font-bold text-[#102344]">
                            {item.anomaly_score !== null ? `${item.anomaly_score}/100` : "—"}
                          </span>
                        </div>
                        <p className="mt-1 line-clamp-2 text-[11px] text-slate-600">
                          {item.summary_explanation}
                        </p>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-8">
                {!selected ? (
                  <EmptyState
                    title="Select an analysis"
                    description="Choose an analysis on the left to inspect its investigation details."
                  />
                ) : (
                  <div className="space-y-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#E8F6FF] p-4">
                      <div>
                        <p className="font-mono text-[11px] text-[#0B3D91]">
                          Tx {selected.transaction_id}
                        </p>
                        <p className="mt-1 text-sm font-bold text-[#102344]">
                          {selected.summary_explanation}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={selected.status} />
                        <span className="rounded-md bg-white px-2.5 py-1 font-bold text-[#0B3D91]">
                          {selected.anomaly_score !== null
                            ? `Index ${selected.anomaly_score}/100`
                            : "No Score"}
                        </span>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <div className="rounded-lg border border-slate-200 p-3">
                        <p className="text-[11px] text-slate-500">Baseline Quality</p>
                        <div className="mt-1">
                          <StatusBadge value={selected.baseline_quality} />
                        </div>
                      </div>
                      <div className="rounded-lg border border-slate-200 p-3">
                        <p className="text-[11px] text-slate-500">Confidence</p>
                        <p className="mt-1 font-semibold uppercase text-[#102344]">
                          {selected.confidence_level}
                        </p>
                      </div>
                      <div className="rounded-lg border border-slate-200 p-3">
                        <p className="text-[11px] text-slate-500">Personal Median / P90</p>
                        <p className="mt-1 font-semibold text-[#102344]">
                          {baseline
                            ? `${formatPaiseToINR(baseline.median_amount_minor)} / ${formatPaiseToINR(baseline.p90_amount_minor)}`
                            : "—"}
                        </p>
                      </div>
                    </div>

                    <div>
                      <h3 className="mb-2 font-semibold text-[#102344]">
                        Why Flagged / Observations ({selected.indicators.length})
                      </h3>
                      {selected.indicators.length === 0 ? (
                        <p className="rounded-lg border border-slate-100 p-3 text-slate-500">
                          No behavioural deviation indicators triggered.
                        </p>
                      ) : (
                        <div className="space-y-2">
                          {selected.indicators.map((ind) => (
                            <div key={ind.id} className="rounded-lg border border-slate-200 p-3">
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-[#0B3D91]">
                                  {ind.indicator_code} · {ind.title}
                                </span>
                                <StatusBadge value={ind.severity} />
                              </div>
                              <p className="mt-1 text-slate-600">{ind.explanation}</p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </div>
          ) : null}

          {/* VIEW 3: BEHAVIOURAL PROFILE */}
          {activeView === "profile" ? (
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[#102344]">
                    Personal Behavioural Profile
                  </h2>
                  <p className="text-xs text-slate-500">
                    Strict causal {baseline?.window_days ?? 90}-day profile across active accounts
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
                <div className="mt-5 space-y-5 text-xs">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                    <div className="rounded-lg bg-[#E8F6FF]/70 p-3">
                      <p className="text-slate-600">Samples</p>
                      <p className="mt-1 text-base font-bold text-[#0B3D91]">
                        {baseline.sample_count}
                      </p>
                    </div>
                    <div className="rounded-lg bg-[#E8F6FF]/70 p-3">
                      <p className="text-slate-600">Median</p>
                      <p className="mt-1 text-base font-bold text-[#102344]">
                        {formatPaiseToINR(baseline.median_amount_minor)}
                      </p>
                    </div>
                    <div className="rounded-lg bg-[#E8F6FF]/70 p-3">
                      <p className="text-slate-600">MAD</p>
                      <p className="mt-1 text-base font-bold text-[#102344]">
                        {formatPaiseToINR(baseline.mad_amount_minor)}
                      </p>
                    </div>
                    <div className="rounded-lg bg-[#E8F6FF]/70 p-3">
                      <p className="text-slate-600">P90</p>
                      <p className="mt-1 text-base font-bold text-[#102344]">
                        {formatPaiseToINR(baseline.p90_amount_minor)}
                      </p>
                    </div>
                    <div className="rounded-lg bg-[#E8F6FF]/70 p-3">
                      <p className="text-slate-600">Known Beneficiaries</p>
                      <p className="mt-1 text-base font-bold text-[#102344]">
                        {baseline.known_counterparties_count}
                      </p>
                    </div>
                  </div>

                  <div>
                    <p className="mb-2 font-medium text-[#102344]">Active IST Hours (00:00–23:59)</p>
                    <div className="flex h-16 items-end gap-1 rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
                      {Array.from({ length: 24 }, (_, hr) => {
                        const key = String(hr).padStart(2, "0");
                        const count = baseline.active_hours_histogram?.[key] ?? 0;
                        const pct = Math.max(8, Math.round((count / maxHourCount) * 100));
                        return (
                          <div
                            key={key}
                            title={`${key}:00 IST — ${count} tx(s)`}
                            className="flex-1 rounded-t bg-[#3BA7F2]"
                            style={{ height: `${count === 0 ? 4 : pct}%`, opacity: count === 0 ? 0.25 : 1 }}
                          />
                        );
                      })}
                    </div>
                  </div>

                  <div>
                    <p className="mb-2 font-medium text-[#102344]">Channel Distribution</p>
                    <div className="flex flex-wrap gap-2">
                      {Object.entries(baseline.channel_distribution || {}).length === 0 ? (
                        <span className="text-slate-500">No channel history recorded yet.</span>
                      ) : (
                        Object.entries(baseline.channel_distribution).map(([ch, cnt]) => (
                          <span
                            key={ch}
                            className="rounded-full border border-[#3BA7F2]/40 bg-[#E8F6FF] px-3 py-1 font-medium text-[#0B3D91]"
                          >
                            {ch}: {cnt}
                          </span>
                        ))
                      )}
                    </div>
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}

          {/* VIEW 4: SIX-FACTOR ANALYSIS */}
          {activeView === "six_factors" ? (
            <div className="space-y-4">
              {!selected ? (
                <EmptyState
                  title="No analysis selected"
                  description="Select or run an analysis to view all six behavioural factors."
                />
              ) : (
                <>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
                    {SIX_FACTORS.map((f) => {
                      const hits = selected.indicators.filter((i) => i.category === f.key);
                      return (
                        <div
                          key={f.key}
                          className={`rounded-xl border p-4 text-xs ${
                            hits.length > 0
                              ? "border-[#3BA7F2] bg-[#E8F6FF]/40"
                              : "border-slate-200 bg-white"
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <h3 className="font-semibold text-[#0B3D91]">{f.title}</h3>
                            <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-[#102344]">
                              {hits.length} hit(s)
                            </span>
                          </div>
                          <p className="mt-1 text-[11px] text-slate-500">{f.desc}</p>
                          <div className="mt-3 space-y-1.5">
                            {hits.length === 0 ? (
                              <p className="text-[11px] text-slate-400">No deviation triggered.</p>
                            ) : (
                              hits.map((h) => (
                                <div key={h.id} className="rounded-lg bg-white p-2 shadow-2xs">
                                  <div className="flex items-center justify-between">
                                    <span className="font-semibold text-[#102344]">
                                      {h.indicator_code}
                                    </span>
                                    <StatusBadge value={h.severity} />
                                  </div>
                                  <p className="mt-1 text-[11px] text-slate-600">{h.explanation}</p>
                                </div>
                              ))
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                  {selected.limitations.length > 0 ? (
                    <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-900">
                      <p className="font-semibold">Model 2 Limitations & Context</p>
                      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px]">
                        {selected.limitations.map((l, idx) => (
                          <li key={idx}>{l}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </>
              )}
            </div>
          ) : null}

          {/* VIEW 5: TRANSACTION TIMELINE */}
          {activeView === "timeline" ? (
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="mb-3 text-sm font-semibold text-[#102344]">
                Chronological Transaction Timeline
              </h2>
              {transactions.length === 0 ? (
                <EmptyState
                  title="No transactions found"
                  description="Ingest or generate synthetic transactions in CONNECT."
                />
              ) : (
                <div className="space-y-2 text-xs">
                  {transactions.map((tx) => (
                    <div
                      key={tx.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 p-3"
                    >
                      <div>
                        <p className="font-semibold text-[#102344]">
                          {tx.counterparty || "Counterparty"} · {tx.transaction_type}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          {formatTimestamp(tx.occurred_at)}
                        </p>
                      </div>
                      <div className="flex items-center gap-3">
                        <StatusBadge value={tx.direction} />
                        <span className="font-bold tabular-nums text-[#102344]">
                          {formatPaiseToINR(tx.amount_minor)}
                        </span>
                        <button
                          type="button"
                          onClick={() => void handleAnalyze(tx.id)}
                          disabled={busyAnalyze}
                          className="rounded-md border border-[#0B3D91] bg-[#E8F6FF] px-2.5 py-1 text-[11px] font-medium text-[#0B3D91] hover:bg-[#DCE9F8]"
                        >
                          Analyse
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : null}

          {/* VIEW 6: RISK & RECOMMENDATIONS */}
          {activeView === "recommendations" ? (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs">
                <h2 className="mb-3 text-sm font-semibold text-[#102344]">
                  Classification Guidance (Non-Fraud Semantics)
                </h2>
                <div className="space-y-2.5">
                  <div className="rounded-lg border border-slate-200 p-3">
                    <StatusBadge value="NORMAL" />
                    <p className="mt-1 text-slate-600">
                      Aligns with personal history. Never a guarantee that a transaction is safe.
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <StatusBadge value="ANOMALOUS" />
                    <p className="mt-1 text-slate-600">
                      Moderate deviation from personal baseline. Review recipient and context.
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <StatusBadge value="HIGHLY_ANOMALOUS" />
                    <p className="mt-1 text-slate-600">
                      Strong multi-factor deviation. Verify through official bank channels; never
                      assume confirmed fraud without investigation.
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <StatusBadge value="INSUFFICIENT_DATA" />
                    <p className="mt-1 text-slate-600">
                      Fewer than 5 causal prior transactions; no anomaly score is assigned.
                    </p>
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs">
                <h2 className="mb-3 text-sm font-semibold text-[#102344]">
                  Official Verification & Escalation Steps
                </h2>
                <ul className="list-disc space-y-2 pl-4 text-slate-700">
                  <li>
                    Verify unexpected high-value or new-beneficiary debits directly in your bank&apos;s
                    official mobile app or branch helpline.
                  </li>
                  <li>
                    Never share OTPs, UPI PINs, or passkeys in response to urgent calls or links.
                  </li>
                  <li>
                    If unauthorized activity is confirmed with your bank, report immediately via{" "}
                    <strong>1930</strong> (India Cyber Crime Helpline) or{" "}
                    <strong>cybercrime.gov.in</strong>.
                  </li>
                </ul>
              </div>
            </div>
          ) : null}

          {/* VIEW 7: FEEDBACK CENTRE */}
          {activeView === "feedback" ? (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs lg:col-span-6">
                <h2 className="text-sm font-semibold text-[#102344]">
                  Submit Audited Feedback
                </h2>
                <p className="mt-1 text-[11px] text-slate-500">
                  Feedback is stored for audit review only and never auto-tunes detection rules.
                </p>
                {!selected ? (
                  <div className="mt-3">
                    <EmptyState
                      title="No analysis selected"
                      description="Select an analysis in Overview or Investigation first."
                    />
                  </div>
                ) : (
                  <form onSubmit={(e) => void handleFeedback(e)} className="mt-4 space-y-3">
                    <div className="rounded-lg bg-[#E8F6FF] p-3">
                      <span className="font-mono text-[11px] text-[#0B3D91]">
                        Analysis {selected.id.slice(0, 12)} · {selected.status}
                      </span>
                    </div>
                    <div className="grid grid-cols-3 gap-2">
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
                          className={`rounded-lg border px-2 py-2 text-[11px] font-medium ${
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
                      placeholder="Optional context note..."
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                    />
                    <button
                      type="submit"
                      disabled={busyFeedback}
                      className="w-full rounded-lg bg-[#0B3D91] px-4 py-2 text-xs font-semibold text-white hover:bg-[#093175] disabled:opacity-60"
                    >
                      {busyFeedback ? "Submitting..." : "Submit Audited Feedback"}
                    </button>
                  </form>
                )}
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs lg:col-span-6">
                <h2 className="mb-3 text-sm font-semibold text-[#102344]">
                  Session Feedback Log ({submittedFeedback.length})
                </h2>
                {submittedFeedback.length === 0 ? (
                  <EmptyState
                    title="No feedback submitted in this session"
                    description="Submitted feedback entries appear here with their audit IDs."
                  />
                ) : (
                  <div className="space-y-2">
                    {submittedFeedback.map((fb) => (
                      <div key={fb.id} className="rounded-lg border border-slate-200 p-3">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-[#0B3D91]">{fb.verdict}</span>
                          <span className="text-[11px] text-slate-500">
                            {formatTimestamp(fb.createdAt)}
                          </span>
                        </div>
                        <p className="mt-1 font-mono text-[11px] text-slate-500">
                          Feedback {fb.id.slice(0, 12)} · Analysis {fb.analysisId.slice(0, 12)}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ) : null}
        </div>
      )}
    </AppShell>
  );
}
