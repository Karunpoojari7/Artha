"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { MetricCard } from "@/components/MetricCard";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { ActivitySparkBars, HorizontalDistributionChart } from "@/components/ui/Chart";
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
  bucket?: string;
  count?: number;
}

interface AlertSummary {
  id: string;
  title: string;
  severity: string;
  status: string;
  priority_score?: number;
  created_at: string;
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
  const { user, accessToken } = useAuth();
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [trends, setTrends] = useState<TrendPoint[]>([]);
  const [alerts, setAlerts] = useState<AlertSummary[]>([]);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [assessments, setAssessments] = useState<AssessmentSummary[]>([]);
  const [txCount, setTxCount] = useState<number | null>(null);
  const [unreviewedIndicators, setUnreviewedIndicators] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [mRes, tRes, alRes, cRes, aRes, txRes, iRes] = await Promise.allSettled([
        apiRequest<DashboardMetrics>("/alerts/dashboard/metrics", { token: accessToken }),
        apiRequest<{ items?: TrendPoint[]; trends?: TrendPoint[] } | TrendPoint[]>(
          "/alerts/dashboard/trends",
          { token: accessToken }
        ),
        apiRequest<{ items?: AlertSummary[] } | AlertSummary[]>("/alerts?limit=5", {
          token: accessToken,
        }),
        apiRequest<{ items?: CaseSummary[] } | CaseSummary[]>("/cases", {
          token: accessToken,
        }),
        apiRequest<{ items?: AssessmentSummary[] } | AssessmentSummary[]>(
          "/risk/assessments",
          { token: accessToken }
        ),
        apiRequest<{ total?: number; items?: unknown[] } | unknown[]>("/transactions?limit=1", {
          token: accessToken,
        }),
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
      if (alRes.status === "fulfilled") {
        const val = alRes.value;
        setAlerts(Array.isArray(val) ? val : (val.items ?? []));
      }
      if (cRes.status === "fulfilled") {
        const val = cRes.value;
        setCases(Array.isArray(val) ? val : (val.items ?? []));
      }
      if (aRes.status === "fulfilled") {
        const val = aRes.value;
        setAssessments(Array.isArray(val) ? val : (val.items ?? []));
      }
      if (txRes.status === "fulfilled") {
        const val = txRes.value;
        setTxCount(
          Array.isArray(val) ? val.length : (val.total ?? val.items?.length ?? 0)
        );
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
  const suspiciousAssessments = assessments.filter((a) => a.score >= 35).length;

  const casesByStatus = cases.reduce<Record<string, number>>((acc, c) => {
    const st = c.status.toUpperCase();
    acc[st] = (acc[st] ?? 0) + 1;
    return acc;
  }, {});

  const severityItems = Object.entries(metrics?.by_severity ?? {}).map(([sev, count]) => ({
    label: sev,
    value: count,
    colorClass:
      sev === "CRITICAL"
        ? "bg-red-600"
        : sev === "HIGH"
          ? "bg-orange-500"
          : sev === "MEDIUM"
            ? "bg-amber-500"
            : "bg-[#1D4ED8]",
  }));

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

          {/* Welcome & Primary Quick Actions */}
          <div className="rounded-2xl border border-[#3BA7F2]/30 bg-gradient-to-r from-[#0B3D91] via-[#104EB3] to-[#1976D2] p-5 text-white shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="text-[11px] font-bold uppercase tracking-widest text-[#7FE7D6]">
                  ARTHA Financial Safety Intelligence
                </p>
                <h2 className="mt-1 text-xl font-extrabold">
                  Welcome, {user?.display_name || user?.email || "ARTHA Member"}
                </h2>
                <p className="mt-1 text-xs text-white/85">
                  Monitor transactions, investigate behavioral deviations, and review scam or risk
                  signals across one unified workspace.
                </p>
              </div>
              <Link
                href="/scam-detector"
                className="rounded-xl bg-white px-4 py-2 text-xs font-bold text-[#0B3D91] shadow-xs hover:bg-[#E8F6FF]"
              >
                Open Scam Scanner
              </Link>
            </div>
            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
              <Link
                href="/transactions"
                className="rounded-xl border border-white/20 bg-white/10 p-3.5 transition hover:bg-white/20"
              >
                <p className="text-xs font-bold text-white">Transactions</p>
                <p className="mt-0.5 text-[11px] text-white/80">
                  Search, filter, and inspect debit/credit activity.
                </p>
              </Link>
              <Link
                href="/anomalies?view=investigation"
                className="rounded-xl border border-white/20 bg-white/10 p-3.5 transition hover:bg-white/20"
              >
                <p className="text-xs font-bold text-white">Investigation</p>
                <p className="mt-0.5 text-[11px] text-white/80">
                  Open Model 2 Transaction Investigation &amp; six-factor evidence.
                </p>
              </Link>
              <Link
                href="/anomalies?view=profile"
                className="rounded-xl border border-white/20 bg-white/10 p-3.5 transition hover:bg-white/20"
              >
                <p className="text-xs font-bold text-white">Behavioural Profile</p>
                <p className="mt-0.5 text-[11px] text-white/80">
                  Inspect personal spending baselines, hours, and beneficiaries.
                </p>
              </Link>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              title="Total Alerts"
              value={metrics?.total_alerts ?? "—"}
              subtitle={`${txCount ?? 0} transaction(s) in scope · ${suspiciousAssessments} elevated assessment(s)`}
              tone="accent"
            />
            <MetricCard
              title="Open Alerts"
              value={metrics?.open_alerts ?? "—"}
              subtitle="Requiring analyst triage or review"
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
              subtitle={`${cases.length} total cases · ${unreviewedIndicators} INTEL indicator(s) NEW · Estimated / Associated Exposure: ${
                metrics?.total_exposure_minor != null
                  ? formatPaiseToINR(metrics.total_exposure_minor)
                  : "N/A"
              }`}
            />
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <Card>
              <CardHeader
                title="Alert Severity Distribution"
                subtitle="Live breakdown across authorized alerts"
                action={
                  <Link
                    href="/alerts"
                    className="text-xs font-medium text-blue-700 hover:underline"
                  >
                    Open Queue
                  </Link>
                }
              />
              <CardBody>
                <HorizontalDistributionChart
                  items={severityItems}
                  emptyLabel="No severity distribution data available."
                />
              </CardBody>
            </Card>

            <Card>
              <CardHeader
                title="Activity Timeline"
                subtitle="Alert volume trend across recent buckets"
              />
              <CardBody>
                <ActivitySparkBars
                  points={trends.map((t, idx) => ({
                    label: t.date || t.bucket || `T-${idx + 1}`,
                    count: t.count ?? 0,
                  }))}
                />
              </CardBody>
            </Card>

            <Card>
              <CardHeader
                title="Intelligence & Case Posture"
                subtitle="Operational investigation & INTEL status"
                action={
                  <Link
                    href="/intel"
                    className="text-xs font-medium text-blue-700 hover:underline"
                  >
                    Open INTEL
                  </Link>
                }
              />
              <CardBody className="space-y-3">
                <div className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                  <span className="font-medium text-slate-700">
                    Unreviewed INTEL Indicators (NEW)
                  </span>
                  <span className="font-semibold tabular-nums text-slate-900">
                    {unreviewedIndicators}
                  </span>
                </div>
                {Object.keys(casesByStatus).length > 0 ? (
                  <div className="grid grid-cols-2 gap-2">
                    {Object.entries(casesByStatus).map(([st, count]) => (
                      <div
                        key={st}
                        className="rounded-md border border-slate-200 bg-white p-2.5"
                      >
                        <StatusBadge value={st} />
                        <p className="mt-1.5 text-lg font-semibold tabular-nums text-slate-900">
                          {count}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">
                    No investigation cases recorded yet.
                  </p>
                )}
              </CardBody>
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <Card>
              <CardHeader
                title="Recent Alerts"
                action={
                  <Link href="/alerts" className="text-xs font-medium text-blue-700 hover:underline">
                    View All
                  </Link>
                }
              />
              <CardBody>
                {alerts.length === 0 ? (
                  <EmptyState
                    title="No alerts yet"
                    description="Evaluate transactions in SENTINEL to generate operational alerts."
                  />
                ) : (
                  <ul className="divide-y divide-slate-100">
                    {alerts.slice(0, 5).map((al) => (
                      <li key={al.id} className="flex items-center justify-between gap-2 py-2.5 text-xs">
                        <div className="min-w-0">
                          <Link
                            href="/alerts"
                            className="block truncate font-medium text-slate-900 hover:text-blue-700"
                          >
                            {al.title}
                          </Link>
                          <p className="text-[11px] text-slate-500">
                            {formatTimestamp(al.created_at)}
                          </p>
                        </div>
                        <StatusBadge value={al.severity} />
                      </li>
                    ))}
                  </ul>
                )}
              </CardBody>
            </Card>

            <Card>
              <CardHeader
                title="Recent Investigation Cases"
                action={
                  <Link href="/cases" className="text-xs font-medium text-blue-700 hover:underline">
                    Manage Cases
                  </Link>
                }
              />
              <CardBody>
                {cases.length === 0 ? (
                  <EmptyState
                    title="No cases yet"
                    description="Create an investigation case from an alert in the Cases workspace."
                  />
                ) : (
                  <ul className="divide-y divide-slate-100">
                    {cases.slice(0, 5).map((c) => (
                      <li key={c.id} className="flex items-center justify-between gap-3 py-2.5 text-xs">
                        <div className="min-w-0">
                          <Link
                            href={`/cases?caseId=${c.id}`}
                            className="block truncate font-medium text-slate-900 hover:text-blue-700"
                          >
                            {c.case_number ? `${c.case_number} · ` : ""}
                            {c.title}
                          </Link>
                          <p className="text-[11px] text-slate-500">
                            Priority {c.priority_level} · {formatTimestamp(c.created_at)}
                          </p>
                        </div>
                        <StatusBadge value={c.status} />
                      </li>
                    ))}
                  </ul>
                )}
              </CardBody>
            </Card>

            <Card>
              <CardHeader
                title="Recent SENTINEL Risk Assessments"
                subtitle="Advisory heuristic indicators only — scores (0–100) are not fraud probabilities"
                action={
                  <Link href="/sentinel" className="text-xs font-medium text-blue-700 hover:underline">
                    Explore
                  </Link>
                }
              />
              <CardBody>
                {assessments.length === 0 ? (
                  <EmptyState
                    title="No assessments yet"
                    description="Evaluate transactions from the Transactions or SENTINEL workspace."
                  />
                ) : (
                  <ul className="divide-y divide-slate-100">
                    {assessments.slice(0, 5).map((a) => (
                      <li key={a.id} className="flex items-center justify-between gap-3 py-2.5 text-xs">
                        <div className="min-w-0">
                          <p className="truncate font-mono text-[11px] text-slate-700">
                            Tx {a.transaction_id.slice(0, 8)}...
                          </p>
                          <p className="text-[11px] text-slate-500">
                            {a.score_type} · {formatTimestamp(a.assessed_at || a.created_at)}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="font-semibold tabular-nums text-slate-900">
                            {a.score}/100
                          </span>
                          <StatusBadge value={a.risk_level} />
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </CardBody>
            </Card>
          </div>
        </div>
      )}
    </AppShell>
  );
}
