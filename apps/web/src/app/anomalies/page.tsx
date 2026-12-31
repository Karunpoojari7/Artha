"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  BookOpen,
  CheckCircle2,
  Clock,
  FileSearch,
  Layers,
  MessageSquare,
  RefreshCw,
  Shield,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  Zap,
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
  const [scope] = useState<"account" | "user">("account");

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
    const params = new URLSearchParams(window.location.search);
    const v = params.get("view") as ViewId | null;
    if (v && VIEWS.some((item) => item.id === v)) {
      queueMicrotask(() => setActiveView(v));
    }
  }, []);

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

  const highAnomalousCount = useMemo(
    () => history.filter((h) => h.status === "HIGHLY_ANOMALOUS").length,
    [history]
  );

  const mediumAnomalousCount = useMemo(
    () => history.filter((h) => h.status === "ANOMALOUS").length,
    [history]
  );

  const txMap = useMemo(() => {
    const map = new Map<string, TxOption>();
    for (const tx of transactions) {
      map.set(tx.id, tx);
    }
    return map;
  }, [transactions]);

  const deviationIndex = useMemo(() => {
    const scored = history
      .map((h) => (h.anomaly_score !== null ? Number(h.anomaly_score) : NaN))
      .filter((n) => Number.isFinite(n));
    if (scored.length === 0) return null;
    const avg = scored.reduce((a, b) => a + b, 0) / scored.length;
    return Math.round(avg);
  }, [history]);

  const analysedPct = useMemo(() => {
    if (transactions.length === 0) return history.length > 0 ? 100 : 0;
    return Math.min(100, Math.round((history.length / transactions.length) * 1000) / 10);
  }, [history.length, transactions.length]);

  const dailySeries = useMemo(() => {
    const allDates = [
      ...history.map((h) => Date.parse(h.created_at || "")),
      ...transactions.map((t) => Date.parse(t.occurred_at || "")),
    ].filter((ms) => Number.isFinite(ms));
    const anchorMs = allDates.length > 0 ? Math.max(...allDates) : 0;
    if (anchorMs === 0) return [];
    const days = 10;
    const buckets = Array.from({ length: days }, (_, idx) => {
      const d = new Date(anchorMs - (days - 1 - idx) * 24 * 60 * 60 * 1000);
      const key = d.toISOString().slice(0, 10);
      const label = d.toLocaleDateString("en-IN", { month: "short", day: "numeric" });
      return { key, label, normal: 0, anomalous: 0 };
    });
    const byKey = new Map(buckets.map((b) => [b.key, b]));
    for (const item of history) {
      const k = (item.created_at || "").slice(0, 10);
      const b = byKey.get(k);
      if (!b) continue;
      if (item.status === "ANOMALOUS" || item.status === "HIGHLY_ANOMALOUS") {
        b.anomalous += 1;
      } else {
        b.normal += 1;
      }
    }
    for (const tx of transactions) {
      const k = (tx.occurred_at || "").slice(0, 10);
      const b = byKey.get(k);
      if (b && b.normal === 0 && b.anomalous === 0) {
        b.normal += 1;
      }
    }
    return buckets;
  }, [history, transactions]);

  const maxHourCount = baseline
    ? Math.max(1, ...Object.values(baseline.active_hours_histogram || { "00": 0 }))
    : 1;

  return (
    <AppShell title="Model 2 — Transaction Intelligence" breadcrumb="Anomalies">
      {/* Non-Fraud Guardrail Notice */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#3BA7F2]/30 bg-white px-4 py-2.5 text-[11px] text-[#102344] shadow-2xs">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 shrink-0 text-[#0B3D91]" />
          <span>
            Behavioral anomaly scores measure statistical deviation from personal baselines — never
            confirmed fraud. <strong>NORMAL</strong> is not a guarantee of safety.
          </span>
        </div>
        {health ? (
          <span className="rounded-full bg-[#E8F6FF] px-2.5 py-0.5 font-semibold text-[#0B3D91]">
            {health.detection_mode} ({health.model_version})
          </span>
        ) : null}
      </div>

      {/* Sub-view Tabs */}
      <div className="mb-4 flex flex-wrap gap-1.5 rounded-xl border border-[#3BA7F2]/20 bg-white p-1.5 shadow-2xs">
        {VIEWS.map((v) => {
          const Icon = v.icon;
          const active = activeView === v.id;
          return (
            <button
              key={v.id}
              type="button"
              onClick={() => setActiveView(v.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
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
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              {/* Main Left 8 Columns */}
              <div className="space-y-5 lg:col-span-8">
                {/* Hero Banner */}
                <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#0B3D91] via-[#104EB3] to-[#1976D2] p-6 text-white shadow-md">
                  <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                    <div className="max-w-xl">
                      <span className="inline-block rounded-full bg-white/15 px-3 py-0.5 text-[10px] font-extrabold uppercase tracking-widest text-[#7FE7D6]">
                        MODULE 2
                      </span>
                      <h1 className="mt-2 text-2xl font-extrabold tracking-tight sm:text-3xl">
                        Transaction Intelligence
                      </h1>
                      <p className="mt-1.5 text-xs text-white/85 sm:text-sm">
                        Detect unusual behavioral activity, investigate deviations, and understand
                        your spending baseline.
                      </p>
                      <div className="mt-4 flex flex-wrap items-center gap-2.5">
                        {transactions.length > 0 ? (
                          <select
                            aria-label="Select transaction to analyze"
                            value={selectedTxId}
                            onChange={(e) => setSelectedTxId(e.target.value)}
                            className="max-w-[230px] rounded-xl border border-white/25 bg-white/10 px-3 py-2 text-xs text-white backdrop-blur-sm focus:outline-none"
                          >
                            {transactions.map((tx) => (
                              <option key={tx.id} value={tx.id} className="text-[#102344]">
                                {formatPaiseToINR(tx.amount_minor)} · {tx.transaction_type}
                              </option>
                            ))}
                          </select>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => void handleAnalyze()}
                          disabled={busyAnalyze || !selectedTxId}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-white px-4 py-2 text-xs font-bold text-[#0B3D91] shadow-sm hover:bg-[#E8F6FF] disabled:opacity-60"
                        >
                          <Zap className="h-3.5 w-3.5 text-[#3BA7F2]" />
                          <span>{busyAnalyze ? "Analyzing..." : "Analyze Transaction"}</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setActiveView("six_factors")}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-white/30 bg-white/10 px-4 py-2 text-xs font-semibold text-white hover:bg-white/20"
                        >
                          <span>View Insights</span>
                          <ArrowRight className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <div className="hidden shrink-0 items-center justify-center sm:flex">
                      <div className="flex h-24 w-24 items-center justify-center rounded-2xl border border-[#7FE7D6]/40 bg-white/10 shadow-inner backdrop-blur-sm">
                        <div className="relative flex items-center justify-center">
                          <Shield className="h-14 w-14 text-[#7FE7D6]" />
                          <span className="absolute text-lg font-extrabold text-white">₹</span>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Quick Actions Row */}
                <div>
                  <h2 className="mb-2.5 text-sm font-bold text-[#102344]">Quick Actions</h2>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                    <button
                      type="button"
                      onClick={() => setActiveView("timeline")}
                      className="flex flex-col justify-between rounded-2xl border border-[#3BA7F2]/25 bg-white p-3.5 text-left shadow-2xs transition hover:border-[#3BA7F2]"
                    >
                      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0B3D91] text-white">
                        <Activity className="h-4 w-4" />
                      </div>
                      <div className="mt-3">
                        <p className="text-xs font-bold text-[#102344]">Transactions</p>
                        <p className="text-[10px] text-slate-500">View &amp; analyze activity</p>
                      </div>
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveView("investigation")}
                      className="flex flex-col justify-between rounded-2xl border border-[#3BA7F2]/25 bg-white p-3.5 text-left shadow-2xs transition hover:border-[#3BA7F2]"
                    >
                      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#1265E8] text-white">
                        <FileSearch className="h-4 w-4" />
                      </div>
                      <div className="mt-3">
                        <p className="text-xs font-bold text-[#102344]">Investigation</p>
                        <p className="text-[10px] text-slate-500">Deep dive into deviations</p>
                      </div>
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveView("profile")}
                      className="flex flex-col justify-between rounded-2xl border border-[#3BA7F2]/25 bg-white p-3.5 text-left shadow-2xs transition hover:border-[#3BA7F2]"
                    >
                      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#3BA7F2] text-white">
                        <BarChart3 className="h-4 w-4" />
                      </div>
                      <div className="mt-3">
                        <p className="text-xs font-bold text-[#102344]">Behavioural Profile</p>
                        <p className="text-[10px] text-slate-500">Spending pattern &amp; baseline</p>
                      </div>
                    </button>
                    <Link
                      href="/alerts"
                      className="flex flex-col justify-between rounded-2xl border border-[#3BA7F2]/25 bg-white p-3.5 text-left shadow-2xs transition hover:border-[#3BA7F2]"
                    >
                      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#E8F6FF] text-[#0B3D91]">
                        <AlertTriangle className="h-4 w-4" />
                      </div>
                      <div className="mt-3">
                        <p className="text-xs font-bold text-[#102344]">Alerts</p>
                        <p className="text-[10px] text-slate-500">Flagged anomalies</p>
                      </div>
                    </Link>
                    <button
                      type="button"
                      onClick={() => setActiveView("feedback")}
                      className="flex flex-col justify-between rounded-2xl border border-[#3BA7F2]/25 bg-white p-3.5 text-left shadow-2xs transition hover:border-[#3BA7F2]"
                    >
                      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#E8F6FF] text-[#0B3D91]">
                        <BookOpen className="h-4 w-4" />
                      </div>
                      <div className="mt-3">
                        <p className="text-xs font-bold text-[#102344]">Reports</p>
                        <p className="text-[10px] text-slate-500">Feedback &amp; audit</p>
                      </div>
                    </button>
                  </div>
                </div>

                {/* Bottom Analytics Row */}
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
                  {/* Overview (Last 30 Days) 4-KPI Card */}
                  <div className="rounded-2xl border border-[#3BA7F2]/25 bg-white p-4 shadow-2xs xl:col-span-7">
                    <h2 className="mb-3 text-sm font-bold text-[#102344]">
                      Overview (Last 30 Days)
                    </h2>
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <div className="rounded-xl bg-[#F4F8FF] p-3">
                        <p className="text-[10px] font-semibold text-slate-500">
                          Total Transactions
                        </p>
                        <p className="mt-1 text-xl font-extrabold text-[#102344]">
                          {transactions.length}
                        </p>
                        <p className="mt-0.5 text-[10px] font-semibold text-[#16A085]">
                          Live CONNECT feed
                        </p>
                      </div>
                      <div className="rounded-xl bg-[#F4F8FF] p-3">
                        <p className="text-[10px] font-semibold text-slate-500">Analysed</p>
                        <p className="mt-1 text-xl font-extrabold text-[#102344]">
                          {history.length}
                        </p>
                        <p className="mt-0.5 text-[10px] font-semibold text-[#0B3D91]">
                          {analysedPct}%
                        </p>
                      </div>
                      <div className="rounded-xl bg-[#F4F8FF] p-3">
                        <p className="text-[10px] font-semibold text-slate-500">Anomalies</p>
                        <p className="mt-1 text-xl font-extrabold text-[#102344]">
                          {anomalousCount}
                        </p>
                        <p className="mt-0.5 text-[10px] font-semibold text-rose-700">
                          {highAnomalousCount} High, {mediumAnomalousCount} Medium
                        </p>
                      </div>
                      <div className="rounded-xl bg-[#E8F8F5] p-3">
                        <p className="text-[10px] font-semibold text-slate-600">
                          Deviation Index
                        </p>
                        <p className="mt-1 text-xl font-extrabold text-[#0B3D91]">
                          {deviationIndex !== null ? `${deviationIndex} / 100` : "—"}
                        </p>
                        <p className="mt-0.5 text-[10px] font-semibold text-[#0E6F5C]">
                          {baseline ? baseline.baseline_status : "Behavioral Deviation"}
                        </p>
                      </div>
                    </div>
                  </div>

                  {/* Transaction Activity Time-Series Chart */}
                  <div className="rounded-2xl border border-[#3BA7F2]/25 bg-white p-4 shadow-2xs xl:col-span-5">
                    <div className="mb-2 flex items-center justify-between">
                      <h2 className="text-sm font-bold text-[#102344]">Transaction Activity</h2>
                      <div className="flex items-center gap-3 text-[10px] font-semibold">
                        <span className="flex items-center gap-1 text-[#0B3D91]">
                          <span className="h-2 w-2 rounded-full bg-[#3BA7F2]" />
                          Normal
                        </span>
                        <span className="flex items-center gap-1 text-rose-600">
                          <span className="h-2 w-2 rounded-full bg-rose-500" />
                          Anomalous
                        </span>
                      </div>
                    </div>
                    {dailySeries.every((d) => d.normal === 0 && d.anomalous === 0) ? (
                      <div className="flex h-28 items-center justify-center text-xs text-slate-500">
                        No timestamped activity yet.
                      </div>
                    ) : (
                      <div className="space-y-1">
                        <div className="flex h-24 items-end gap-1.5 border-b border-slate-100 pb-1">
                          {dailySeries.map((bucket) => {
                            const maxDay = Math.max(
                              1,
                              ...dailySeries.map((b) => b.normal + b.anomalous)
                            );
                            const normH = Math.round((bucket.normal / maxDay) * 76);
                            const anomH = Math.round((bucket.anomalous / maxDay) * 76);
                            return (
                              <div
                                key={bucket.key}
                                title={`${bucket.label}: ${bucket.normal} normal, ${bucket.anomalous} anomalous`}
                                className="flex flex-1 flex-col items-center justify-end gap-0.5"
                              >
                                {anomH > 0 ? (
                                  <div
                                    className="w-full rounded-t bg-rose-500"
                                    style={{ height: `${Math.max(4, anomH)}px` }}
                                  />
                                ) : null}
                                {normH > 0 ? (
                                  <div
                                    className="w-full rounded-t bg-[#3BA7F2]"
                                    style={{ height: `${Math.max(4, normH)}px` }}
                                  />
                                ) : (
                                  <div className="h-1 w-full rounded bg-slate-100" />
                                )}
                              </div>
                            );
                          })}
                        </div>
                        <div className="flex justify-between text-[9px] text-slate-400">
                          <span>{dailySeries[0]?.label}</span>
                          <span>{dailySeries[Math.floor(dailySeries.length / 2)]?.label}</span>
                          <span>{dailySeries[dailySeries.length - 1]?.label}</span>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* Right Rail (4 Columns) */}
              <div className="space-y-5 lg:col-span-4">
                {/* Detection Engine Card */}
                <div className="rounded-2xl border border-[#3BA7F2]/25 bg-white p-5 shadow-2xs">
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-bold text-[#102344]">Detection Engine</h2>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                        health?.status === "ok" || health?.status === "healthy"
                          ? "bg-[#E8F8F5] text-[#0E6F5C]"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {health ? "Active" : "Checking"}
                    </span>
                  </div>
                  <p className="mt-2 font-mono text-xs font-semibold text-[#0B3D91]">
                    {health
                      ? `${health.detection_mode} (${health.model_version})`
                      : "statistical_behavioral_v1 (m2-1.0.0)"}
                  </p>
                  <div className="mt-3 grid grid-cols-3 gap-2">
                    {["Amount", "Frequency", "Beneficiary", "Timing", "Behavioural", "Relationship"].map(
                      (factor) => (
                        <div
                          key={factor}
                          className="flex items-center gap-1 rounded-lg bg-[#F4F8FF] px-2 py-1.5 text-[11px] font-semibold text-[#102344]"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#16A085]" />
                          <span className="truncate">{factor}</span>
                        </div>
                      )
                    )}
                  </div>
                </div>

                {/* Recent Alerts Card */}
                <div className="rounded-2xl border border-[#3BA7F2]/25 bg-white p-5 shadow-2xs">
                  <div className="mb-3 flex items-center justify-between">
                    <h2 className="text-sm font-bold text-[#102344]">Recent Alerts</h2>
                    <button
                      type="button"
                      onClick={() => setActiveView("investigation")}
                      className="text-xs font-semibold text-[#0B3D91] hover:underline"
                    >
                      View All →
                    </button>
                  </div>
                  {history.filter(
                    (h) => h.status === "ANOMALOUS" || h.status === "HIGHLY_ANOMALOUS"
                  ).length === 0 ? (
                    <EmptyState
                      title="No flagged anomalies"
                      description="Run an analysis or review baseline status."
                    />
                  ) : (
                    <div className="space-y-2.5">
                      {history
                        .filter(
                          (h) => h.status === "ANOMALOUS" || h.status === "HIGHLY_ANOMALOUS"
                        )
                        .slice(0, 4)
                        .map((item) => {
                          const linkedTx = txMap.get(item.transaction_id);
                          return (
                            <button
                              key={item.id}
                              type="button"
                              onClick={() => void handleSelectAnalysis(item, "investigation")}
                              className="flex w-full items-start justify-between gap-2 rounded-xl border border-slate-100 bg-[#F4F8FF]/60 p-3 text-left transition hover:border-[#3BA7F2]"
                            >
                              <div className="min-w-0">
                                <p className="truncate text-xs font-bold text-[#102344]">
                                  {linkedTx
                                    ? `${formatPaiseToINR(linkedTx.amount_minor)} · ${
                                        linkedTx.counterparty || linkedTx.transaction_type
                                      }`
                                    : item.summary_explanation}
                                </p>
                                <p className="mt-0.5 text-[10px] text-slate-500">
                                  {formatTimestamp(item.created_at)}
                                </p>
                              </div>
                              <StatusBadge value={item.status} />
                            </button>
                          );
                        })}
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
