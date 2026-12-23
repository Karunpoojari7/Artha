"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { MetricCard } from "@/components/MetricCard";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";
import { formatPaiseToINR, formatTimestamp } from "@/lib/format";

interface DashboardMetrics {
  total_alerts?: number;
  open_alerts?: number;
  by_severity?: Record<string, number>;
  by_status?: Record<string, number>;
  total_exposure_minor?: number;
}

interface TrendPoint {
  date?: string;
  count?: number;
}

interface CaseSummary {
  id: string;
  case_number?: string;
  title: string;
  status: string;
  severity: string;
  priority_level: string;
  created_at: string;
}

interface AssessmentSummary {
  id: string;
  transaction_id: string;
  score: number;
  risk_level: string;
  score_type: string;
  assessed_at?: string;
  created_at?: string;
}

export default function DashboardPage() {
  const { accessToken } = useAuth();
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [trends, setTrends] = useState<TrendPoint[]>([]);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [assessments, setAssessments] = useState<AssessmentSummary[]>([]);
  const [unreviewedIndicators, setUnreviewedIndicators] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [mRes, tRes, cRes, aRes, iRes] = await Promise.allSettled([
        apiRequest<DashboardMetrics>("/alerts/dashboard/metrics", { token: accessToken }),
        apiRequest<{ items?: TrendPoint[]; trends?: TrendPoint[] } | TrendPoint[]>(
          "/alerts/dashboard/trends",
          { token: accessToken }
        ),
        apiRequest<{ items?: CaseSummary[] } | CaseSummary[]>("/cases", {
          token: accessToken,
        }),
        apiRequest<{ items?: AssessmentSummary[] } | AssessmentSummary[]>(
          "/risk/assessments",
          { token: accessToken }
        ),
        apiRequest<{ total?: number }>("/intel/indicators?verification_status=NEW", {
          token: accessToken,
        }),
      ]);

      if (mRes.status === "fulfilled") {
        setMetrics(mRes.value);
      } else {
        setError(
          mRes.reason instanceof ApiError
            ? mRes.reason.message
            : "Alert dashboard metrics endpoint is unavailable."
        );
      }

      if (tRes.status === "fulfilled") {
        const val = tRes.value;
        setTrends(Array.isArray(val) ? val : (val.items ?? val.trends ?? []));
      }
      if (cRes.status === "fulfilled") {
        const val = cRes.value;
        setCases(Array.isArray(val) ? val : (val.items ?? []));
      }
      if (aRes.status === "fulfilled") {
        const val = aRes.value;
        setAssessments(Array.isArray(val) ? val : (val.items ?? []));
      }
      if (iRes.status === "fulfilled") {
        setUnreviewedIndicators(iRes.value.total ?? 0);
      }
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadData();
    });
  }, [loadData]);

  const criticalHighCount =
    (metrics?.by_severity?.CRITICAL ?? 0) + (metrics?.by_severity?.HIGH ?? 0);
  const openCasesCount = cases.filter(
    (c) => !["RESOLVED", "CLOSED"].includes(c.status.toUpperCase())
  ).length;

  const casesByStatus = cases.reduce<Record<string, number>>((acc, c) => {
    const st = c.status.toUpperCase();
    acc[st] = (acc[st] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <AppShell title="Executive Overview" breadcrumb="Dashboard">
      {loading ? (
        <LoadingState message="Loading live ARTHA intelligence metrics..." />
      ) : (
        <div className="space-y-6">
          {error ? (
            <ErrorState
              title="Dashboard Metrics Unavailable"
              message={error}
              onRetry={() => void loadData()}
            />
          ) : null}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              title="Total Alerts"
              value={metrics?.total_alerts ?? "—"}
              subtitle="Across authorized scope"
              tone="accent"
            />
            <MetricCard
              title="Open Alerts"
              value={metrics?.open_alerts ?? "—"}
              subtitle="Requiring triage or review"
              tone="warning"
            />
            <MetricCard
              title="Critical / High Alerts"
              value={metrics ? criticalHighCount : "—"}
              subtitle="Priority investigation queue"
              tone="danger"
            />
            <MetricCard
              title="Open Investigations"
              value={openCasesCount}
              subtitle={`${cases.length} total cases · ${unreviewedIndicators} INTEL indicator(s) NEW · ${
                metrics?.total_exposure_minor != null
                  ? formatPaiseToINR(metrics.total_exposure_minor)
                  : "Exposure N/A"
              }`}
            />
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Severity Distribution */}
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">
                  Alert Severity Distribution
                </h2>
                <Link
                  href="/alerts"
                  className="text-xs font-medium text-blue-700 hover:underline"
                >
                  Open Alert Queue
                </Link>
              </div>
              {metrics?.by_severity && Object.keys(metrics.by_severity).length > 0 ? (
                <div className="mt-4 space-y-3">
                  {Object.entries(metrics.by_severity).map(([sev, count]) => {
                    const total = Math.max(metrics.total_alerts ?? 1, 1);
                    const pct = Math.round((count / total) * 100);
                    return (
                      <div key={sev} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <StatusBadge value={sev} />
                          <span className="font-medium tabular-nums text-slate-700">
                            {count} ({pct}%)
                          </span>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                          <div
                            className="h-full rounded-full bg-blue-700"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="mt-4 text-xs text-slate-500">
                  No severity distribution data available.
                </p>
              )}
            </section>

            {/* Cases by Lifecycle Status */}
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">
                  Cases by Lifecycle Status
                </h2>
                <Link
                  href="/cases"
                  className="text-xs font-medium text-blue-700 hover:underline"
                >
                  Manage Cases
                </Link>
              </div>
              {Object.keys(casesByStatus).length > 0 ? (
                <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
                  {Object.entries(casesByStatus).map(([st, count]) => (
                    <div
                      key={st}
                      className="rounded-md border border-slate-200 bg-slate-50 p-3"
                    >
                      <StatusBadge value={st} />
                      <p className="mt-2 text-xl font-semibold tabular-nums text-slate-900">
                        {count}
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-4 text-xs text-slate-500">
                  No investigation cases recorded yet.
                </p>
              )}
            </section>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Recent Cases */}
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900">
                Recent Investigation Cases
              </h2>
              {cases.length === 0 ? (
                <div className="mt-3">
                  <EmptyState
                    title="No cases yet"
                    description="Create an investigation case from an alert in the Cases workspace."
                  />
                </div>
              ) : (
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500">
                      <tr>
                        <th className="py-2 font-medium">Case</th>
                        <th className="py-2 font-medium">Severity</th>
                        <th className="py-2 font-medium">Status</th>
                        <th className="py-2 font-medium">Created</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {cases.slice(0, 5).map((c) => (
                        <tr key={c.id}>
                          <td className="py-2.5 font-medium text-slate-800">
                            {c.case_number ? `${c.case_number} · ` : ""}
                            {c.title}
                          </td>
                          <td className="py-2.5">
                            <StatusBadge value={c.severity} />
                          </td>
                          <td className="py-2.5">
                            <StatusBadge value={c.status} />
                          </td>
                          <td className="py-2.5 text-slate-500">
                            {formatTimestamp(c.created_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* Recent SENTINEL Risk Assessments & Alert Trends */}
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">
                  Recent SENTINEL Risk Signals
                </h2>
                <Link
                  href="/sentinel"
                  className="text-xs font-medium text-blue-700 hover:underline"
                >
                  Open SENTINEL
                </Link>
              </div>
              <p className="mt-1 text-[11px] text-slate-500">
                Advisory heuristic indicators only — not calibrated probabilities of fraud.
              </p>
              {assessments.length === 0 ? (
                <div className="mt-3">
                  <EmptyState
                    title="No risk assessments"
                    description="Run an assessment from the Transactions or SENTINEL workspace."
                  />
                </div>
              ) : (
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500">
                      <tr>
                        <th className="py-2 font-medium">Transaction</th>
                        <th className="py-2 font-medium">Score</th>
                        <th className="py-2 font-medium">Level</th>
                        <th className="py-2 font-medium">Type</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {assessments.slice(0, 5).map((a) => (
                        <tr key={a.id}>
                          <td className="py-2.5 font-mono text-[11px] text-slate-700">
                            {a.transaction_id.slice(0, 12)}...
                          </td>
                          <td className="py-2.5 font-semibold tabular-nums">
                            {a.score}
                          </td>
                          <td className="py-2.5">
                            <StatusBadge value={a.risk_level} />
                          </td>
                          <td className="py-2.5 text-slate-500">
                            {a.score_type}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {trends.length > 0 ? (
                <div className="mt-4 border-t border-slate-100 pt-3">
                  <p className="text-xs font-medium text-slate-700">
                    Alert Trend Points ({trends.length} periods)
                  </p>
                </div>
              ) : null}
            </section>
          </div>
        </div>
      )}
    </AppShell>
  );
}
