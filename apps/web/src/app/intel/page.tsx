"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  InvestigationContextBar,
  useCaseQueryContext,
} from "@/components/InvestigationContextBar";
import { MetricCard } from "@/components/MetricCard";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";
import { formatPaiseToINR, formatTimestamp } from "@/lib/format";

interface IntelOverview {
  engine_version: string;
  scoring_version: string;
  total_findings: number;
  unreviewed_findings: number;
  latest_analysis?: {
    id: string;
    transactions_analyzed: number;
    deduplicated_exposure_minor: number;
    created_at: string;
  } | null;
}

interface IntelFinding {
  id: string;
  pattern_code: string;
  detection_category: string;
  title: string;
  detection_method: string;
  feature_version: string;
  scoring_version: string;
  evidential_strength: string;
  confidence_rationale: string;
  intel_score: number;
  score_breakdown_json: Record<string, unknown>;
  transaction_refs_json: string[];
  entity_refs_json: string[];
  deduplicated_exposure_minor: number;
  window_start: string;
  window_end: string;
  explanation: string;
  limitations_json: string[];
  suggested_actions_json: string[];
  review_status: string;
  detected_at: string;
}

interface IntelFindingDetail extends IntelFinding {
  correlations: Array<{
    id: string;
    source_module: string;
    source_type: string;
    source_id: string;
    correlation_reason: string;
  }>;
  review_events: Array<{
    id: string;
    action: string;
    new_status: string | null;
    observation: string | null;
    created_at: string;
  }>;
}

interface NetworkIntel {
  total_entities: number;
  total_relationships: number;
  observed_relationships: number;
  inferred_relationships: number;
  analytical_hypotheses: Array<{ tier: string; statement: string }>;
}

interface IntelIndicator {
  id: string;
  indicator_type: string;
  protected_value: string;
  source_type: string;
  source_name: string;
  provenance_json?: {
    latest_verification?: {
      reviewer_email?: string;
      reviewed_at?: string;
      reason?: string;
      basis?: string;
    };
    verification_history?: Array<{
      reviewer_email?: string;
      reviewed_at?: string;
      previous_status?: string;
      new_status?: string;
      reason?: string;
      basis?: string;
    }>;
  };
  epistemic_class: string;
  confidence_level: string;
  verification_status: string;
  collected_at: string;
  expires_at?: string | null;
  analyst_notes: string | null;
  linked_alert_id: string | null;
  linked_case_id: string | null;
}

interface TraceContextRel {
  id: string;
  source_indicator_id: string;
  target_indicator_id: string;
  relationship_type: string;
  classification: string;
  source_name: string;
  verification_status: string;
  contradiction_detected?: boolean;
}

interface ProviderInfo {
  provider_id: string;
  display_name: string;
  capabilities: string[];
  source_reliability: string;
  is_synthetic: boolean;
  status: string;
}

interface MultiProviderResult {
  aggregated_confidence: string;
  conflict_detected: boolean;
  conflict_summary: string | null;
  stale_observations_count: number;
  observations: Array<{
    provider_id: string;
    source_reliability: string;
    confidence_level: string;
    is_stale: boolean;
    expires_at: string | null;
    summary: string;
  }>;
}

export default function IntelPage() {
  const { accessToken, user } = useAuth();
  const { caseId: queryCaseId } = useCaseQueryContext();
  const [overview, setOverview] = useState<IntelOverview | null>(null);
  const [findings, setFindings] = useState<IntelFinding[]>([]);
  const [selected, setSelected] = useState<IntelFindingDetail | null>(null);
  const [network, setNetwork] = useState<NetworkIntel | null>(null);
  const [indicators, setIndicators] = useState<IntelIndicator[]>([]);
  const [traceContext, setTraceContext] = useState<TraceContextRel[]>([]);
  const [indicatorQuery, setIndicatorQuery] = useState("");
  const [newIndType, setNewIndType] = useState("domain");
  const [newIndValue, setNewIndValue] = useState("");
  const [newIndSource, setNewIndSource] = useState("analyst_investigation");
  const [verifyReason, setVerifyReason] = useState("");
  const [verifyBasis, setVerifyBasis] = useState("evidence_backed_review");
  const [lookupResult, setLookupResult] = useState<string | null>(null);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [multiQuery, setMultiQuery] = useState<MultiProviderResult | null>(null);
  const [windowDays, setWindowDays] = useState(30);
  const [reviewFilter, setReviewFilter] = useState("");
  const [observation, setObservation] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const isAnalystOrAdmin = ["analyst", "admin"].includes(
    (user?.role ?? "").toLowerCase()
  );

  const loadIntel = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const qs = reviewFilter ? `?review_status=${reviewFilter}` : "";
      const indQs = indicatorQuery ? `?q=${encodeURIComponent(indicatorQuery)}` : "";
      const [ov, fRes, net, indRes, tcRes, provRes] = await Promise.all([
        apiRequest<IntelOverview>("/intel/overview", { token: accessToken }),
        apiRequest<{ items?: IntelFinding[] }>(`/intel/findings${qs}`, {
          token: accessToken,
        }),
        apiRequest<NetworkIntel>("/intel/network", { token: accessToken }).catch(
          () => null
        ),
        apiRequest<{ items?: IntelIndicator[] }>(`/intel/indicators${indQs}`, {
          token: accessToken,
        }).catch(() => ({ items: [] })),
        apiRequest<{ items?: TraceContextRel[] }>("/intel/trace/context", {
          token: accessToken,
        }).catch(() => ({ items: [] })),
        apiRequest<{ items?: ProviderInfo[] }>("/intel/providers", {
          token: accessToken,
        }).catch(() => ({ items: [] })),
      ]);
      setOverview(ov);
      setFindings(fRes.items ?? []);
      setNetwork(net);
      setIndicators(indRes.items ?? []);
      setTraceContext(tcRes.items ?? []);
      setProviders(provRes.items ?? []);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load ARTHA INTEL workspace."
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken, reviewFilter, indicatorQuery]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadIntel();
    });
  }, [loadIntel]);

  const runAnalysis = async () => {
    if (!accessToken) return;
    setMsg(null);
    try {
      const res = await apiRequest<{
        analysis: { transactions_analyzed: number; findings_count: number };
      }>("/intel/analyze", {
        method: "POST",
        token: accessToken,
        body: { window_days: windowDays, max_transactions: 1000 },
      });
      await loadIntel();
      setMsg(
        `Analysis complete: ${res.analysis.transactions_analyzed} transactions evaluated, ${res.analysis.findings_count} pattern(s) surfaced.`
      );
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Analysis failed.");
    }
  };

  const selectFinding = async (id: string) => {
    if (!accessToken) return;
    try {
      const detail = await apiRequest<IntelFindingDetail>(
        `/intel/findings/${id}`,
        { token: accessToken }
      );
      setSelected(detail);
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Could not load detail.");
    }
  };

  const createIndicator = async () => {
    if (!accessToken || !newIndValue.trim()) return;
    setMsg(null);
    try {
      await apiRequest("/intel/indicators", {
        method: "POST",
        token: accessToken,
        body: {
          indicator_type: newIndType,
          indicator_value: newIndValue.trim(),
          source_name: newIndSource.trim() || "analyst_investigation",
          source_type: "analyst_submitted",
          epistemic_class: "unverified_intel",
        },
      });
      setNewIndValue("");
      await loadIntel();
      setMsg("Intelligence indicator recorded as NEW (unverified).");
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Failed to create indicator.");
    }
  };

  const lookupInfra = async () => {
    if (!accessToken || !newIndValue.trim()) return;
    setLookupResult(null);
    try {
      const res = await apiRequest<{ summary: string; caveat: string }>(
        "/intel/providers/lookup",
        {
          method: "POST",
          token: accessToken,
          body: {
            indicator_type: newIndType === "ip_address" ? "ip_address" : "domain",
            indicator_value: newIndValue.trim(),
          },
        }
      );
      setLookupResult(`${res.summary} (${res.caveat})`);
    } catch (err) {
      setLookupResult(err instanceof ApiError ? err.message : "Lookup failed.");
    }
  };

  const compareProviders = async () => {
    if (!accessToken || !newIndValue.trim()) return;
    setMultiQuery(null);
    setMsg(null);
    try {
      const res = await apiRequest<MultiProviderResult>("/intel/providers/query", {
        method: "POST",
        token: accessToken,
        body: {
          indicator_type: newIndType,
          indicator_value: newIndValue.trim(),
        },
      });
      setMultiQuery(res);
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Multi-provider query failed.");
    }
  };

  const transitionIndicator = async (
    id: string,
    newStatus: "UNDER_REVIEW" | "VERIFIED" | "REJECTED" | "EXPIRED",
    expectedCurrentStatus: string
  ) => {
    if (!accessToken) return;
    setMsg(null);
    try {
      await apiRequest(`/intel/indicators/${id}/lifecycle`, {
        method: "POST",
        token: accessToken,
        body: {
          new_status: newStatus,
          reason: verifyReason.trim() || "Analyst lifecycle review",
          basis: verifyBasis,
          expected_current_status: expectedCurrentStatus,
        },
      });
      setVerifyReason("");
      await loadIntel();
      setMsg(`Indicator transitioned to ${newStatus}.`);
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Lifecycle update failed.");
    }
  };

  const submitReview = async (statusValue: "RELEVANT" | "NOT_RELEVANT") => {
    if (!accessToken || !selected) return;
    setMsg(null);
    try {
      await apiRequest(`/intel/findings/${selected.id}/review`, {
        method: "POST",
        token: accessToken,
        body: {
          review_status: statusValue,
          observation: observation.trim() || undefined,
        },
      });
      setObservation("");
      await loadIntel();
      await selectFinding(selected.id);
      setMsg(`Finding marked ${statusValue}.`);
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Review failed.");
    }
  };

  return (
    <AppShell title="ARTHA INTEL Analytics" breadcrumb="INTEL">
      <InvestigationContextBar activeStep="intel" caseId={queryCaseId} />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <div className="text-xs text-slate-600">
          <strong className="text-slate-900">Investigative Intelligence:</strong>{" "}
          Priority scores rank investigative leads only — never calibrated fraud
          probabilities or guilt determinations.
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={windowDays}
            onChange={(e) => setWindowDays(Number(e.target.value))}
            aria-label="Analysis window"
            className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
            <option value={365}>Last 365 days</option>
          </select>
          <select
            value={reviewFilter}
            onChange={(e) => setReviewFilter(e.target.value)}
            aria-label="Filter review status"
            className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="">All Review States</option>
            <option value="UNREVIEWED">UNREVIEWED</option>
            <option value="RELEVANT">RELEVANT</option>
            <option value="NOT_RELEVANT">NOT_RELEVANT</option>
          </select>
          <button
            type="button"
            onClick={() => void runAnalysis()}
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800"
          >
            Run INTEL Analysis
          </button>
        </div>
      </div>

      {msg ? (
        <div className="mb-4 rounded border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
          {msg}
        </div>
      ) : null}

      {loading ? (
        <LoadingState message="Loading ARTHA INTEL analytics..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadIntel()} />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              title="Intelligence Leads"
              value={overview?.total_findings ?? 0}
              subtitle={overview?.engine_version ?? "intel-v1.0"}
              tone="accent"
            />
            <MetricCard
              title="Unreviewed Leads"
              value={overview?.unreviewed_findings ?? 0}
              subtitle="Awaiting analyst triage"
              tone="warning"
            />
            <MetricCard
              title="Deduplicated Exposure"
              value={
                overview?.latest_analysis
                  ? formatPaiseToINR(
                      overview.latest_analysis.deduplicated_exposure_minor
                    )
                  : "—"
              }
              subtitle="Unique transactions only"
            />
            <MetricCard
              title="Network Graph"
              value={
                network
                  ? `${network.observed_relationships} obs / ${network.inferred_relationships} inf`
                  : "—"
              }
              subtitle="TRACE observed vs inferred"
            />
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="lg:col-span-6">
              {findings.length === 0 ? (
                <EmptyState
                  title="No intelligence findings"
                  description="Run ARTHA INTEL Analysis over your authorized transactions to surface explainable leads."
                />
              ) : (
                <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                      <tr>
                        <th className="px-3 py-2.5 font-medium">Pattern</th>
                        <th className="px-3 py-2.5 font-medium">Score</th>
                        <th className="px-3 py-2.5 font-medium">Strength</th>
                        <th className="px-3 py-2.5 font-medium">Review</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {findings.map((f) => (
                        <tr
                          key={f.id}
                          onClick={() => void selectFinding(f.id)}
                          className={`cursor-pointer hover:bg-slate-50 ${
                            selected?.id === f.id ? "bg-blue-50/50" : ""
                          }`}
                        >
                          <td className="px-3 py-2.5">
                            <p className="font-medium text-slate-900">
                              {f.pattern_code} · {f.title}
                            </p>
                            <p className="text-[11px] text-slate-500">
                              {f.transaction_refs_json.length} tx &middot;{" "}
                              {formatPaiseToINR(f.deduplicated_exposure_minor)}
                            </p>
                          </td>
                          <td className="px-3 py-2.5 font-semibold tabular-nums">
                            {f.intel_score}
                          </td>
                          <td className="px-3 py-2.5">
                            <StatusBadge value={f.evidential_strength} />
                          </td>
                          <td className="px-3 py-2.5">
                            <StatusBadge value={f.review_status} />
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
                  title="Select an intelligence lead"
                  description="Inspect pattern rationale, correlated modules, uncertainties/limitations, and analyst review actions."
                />
              ) : (
                <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 text-xs">
                  <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3">
                    <div>
                      <h2 className="text-sm font-semibold text-slate-900">
                        {selected.pattern_code}: {selected.title}
                      </h2>
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        {selected.detection_method} &middot;{" "}
                        {selected.feature_version} &middot;{" "}
                        {selected.scoring_version}
                      </p>
                    </div>
                    <StatusBadge value={selected.review_status} />
                  </div>

                  <p className="text-slate-700">{selected.explanation}</p>
                  <p className="text-[11px] text-slate-500">
                    Window: {formatTimestamp(selected.window_start)} to{" "}
                    {formatTimestamp(selected.window_end)}
                  </p>

                  <div>
                    <h3 className="font-semibold text-slate-700">
                      Limitations &amp; Uncertainties
                    </h3>
                    <ul className="mt-1 list-disc pl-4 text-slate-600">
                      {selected.limitations_json.map((l, idx) => (
                        <li key={idx}>{l}</li>
                      ))}
                    </ul>
                  </div>

                  <div>
                    <h3 className="font-semibold text-slate-700">
                      Suggested Next Steps
                    </h3>
                    <ul className="mt-1 list-disc pl-4 text-slate-600">
                      {selected.suggested_actions_json.map((a, idx) => (
                        <li key={idx}>{a}</li>
                      ))}
                    </ul>
                  </div>

                  {selected.correlations.length > 0 ? (
                    <div>
                      <h3 className="font-semibold text-slate-700">
                        Correlated Platform Signals ({selected.correlations.length})
                      </h3>
                      <ul className="mt-1 space-y-1">
                        {selected.correlations.map((c) => (
                          <li
                            key={c.id}
                            className="rounded border border-slate-100 bg-slate-50 p-2"
                          >
                            <strong>{c.source_module}</strong> ({c.source_type}):{" "}
                            {c.correlation_reason}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  {isAnalystOrAdmin ? (
                    <div className="space-y-2 border-t border-slate-100 pt-3">
                      <h3 className="font-semibold text-slate-700">
                        Analyst Lead Review
                      </h3>
                      <input
                        type="text"
                        value={observation}
                        onChange={(e) => setObservation(e.target.value)}
                        placeholder="Investigative observation..."
                        className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => void submitReview("RELEVANT")}
                          className="rounded bg-blue-700 px-3 py-1.5 font-medium text-white hover:bg-blue-800"
                        >
                          Mark Relevant
                        </button>
                        <button
                          type="button"
                          onClick={() => void submitReview("NOT_RELEVANT")}
                          className="rounded border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50"
                        >
                          Mark Not Relevant
                        </button>
                      </div>
                    </div>
                  ) : null}
                </div>
              )}
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Intelligence Indicators &amp; Infrastructure Context ({indicators.length})
                </h2>
                <p className="text-xs text-slate-500">
                  Unverified indicators do not establish criminal activity or common ownership.
                </p>
              </div>
              <input
                type="search"
                value={indicatorQuery}
                onChange={(e) => setIndicatorQuery(e.target.value)}
                placeholder="Search indicators or source..."
                className="rounded-md border border-slate-300 px-3 py-1.5 text-xs"
              />
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2 border-b border-slate-100 pb-3">
              <select
                value={newIndType}
                onChange={(e) => setNewIndType(e.target.value)}
                className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
              >
                <option value="domain">Domain</option>
                <option value="ip_address">IP Address</option>
                <option value="counterparty">Counterparty</option>
                <option value="merchant">Merchant</option>
                <option value="bank_account">Bank Account</option>
                <option value="device">Device</option>
              </select>
              <input
                type="text"
                value={newIndValue}
                onChange={(e) => setNewIndValue(e.target.value)}
                placeholder="e.g. pay-verify-synth.example or 198.51.100.42"
                className="min-w-[240px] flex-1 rounded border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="text"
                value={newIndSource}
                onChange={(e) => setNewIndSource(e.target.value)}
                placeholder="Source name"
                className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="button"
                onClick={() => void createIndicator()}
                className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                Add Indicator
              </button>
              <button
                type="button"
                onClick={() => void lookupInfra()}
                className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Infra Lookup
              </button>
              <button
                type="button"
                onClick={() => void compareProviders()}
                className="rounded border border-blue-300 bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-800 hover:bg-blue-100"
              >
                Compare Sources
              </button>
            </div>

            {providers.length > 0 ? (
              <div className="mt-2 flex flex-wrap gap-2">
                {providers.map((p) => (
                  <span
                    key={p.provider_id}
                    className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-700"
                  >
                    <strong>{p.display_name}</strong> · {p.source_reliability} · {p.status}
                    {p.is_synthetic ? " (synthetic)" : ""}
                  </span>
                ))}
              </div>
            ) : null}

            {multiQuery ? (
              <div className="mt-2 space-y-1.5 rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">
                    Multi-Source Comparison · Aggregated: {multiQuery.aggregated_confidence}
                    {multiQuery.stale_observations_count > 0
                      ? ` · ${multiQuery.stale_observations_count} stale`
                      : ""}
                  </span>
                  {multiQuery.conflict_detected ? (
                    <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
                      CONFLICT DETECTED
                    </span>
                  ) : null}
                </div>
                {multiQuery.conflict_summary ? (
                  <p className="text-[11px] text-amber-800">{multiQuery.conflict_summary}</p>
                ) : null}
                <div className="space-y-1">
                  {multiQuery.observations.map((o) => (
                    <div
                      key={o.provider_id}
                      className="rounded border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] text-slate-700"
                    >
                      <strong>{o.provider_id}</strong> ({o.source_reliability}) · confidence:{" "}
                      {o.confidence_level}
                      {o.is_stale ? " · [EXPIRED/STALE]" : ""} — {o.summary}
                    </div>
                  ))}
                </div>
              </div>
            ) : null}

            {lookupResult ? (
              <div className="mt-2 rounded border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
                {lookupResult}
              </div>
            ) : null}

            {isAnalystOrAdmin && indicators.length > 0 ? (
              <div className="mt-3 flex flex-wrap items-center gap-2 rounded border border-slate-200 bg-slate-50 px-3 py-2">
                <span className="text-[11px] font-semibold text-slate-700">
                  Verification Basis:
                </span>
                <select
                  value={verifyBasis}
                  onChange={(e) => setVerifyBasis(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                >
                  <option value="evidence_backed_review">Evidence-Backed Review</option>
                  <option value="analyst_corroboration">Analyst Corroboration</option>
                  <option value="contradicted_by_evidence">Contradicted by Evidence</option>
                  <option value="ttl_expired">TTL Expired</option>
                </select>
                <input
                  type="text"
                  value={verifyReason}
                  onChange={(e) => setVerifyReason(e.target.value)}
                  placeholder="Document verification/rejection reason (min 5 chars)..."
                  className="min-w-[260px] flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                />
              </div>
            ) : null}

            {indicators.length === 0 ? (
              <div className="mt-3">
                <EmptyState
                  title="No intelligence indicators recorded"
                  description="Add an indicator or run an infrastructure lookup to enrich investigations."
                />
              </div>
            ) : (
              <div className="mt-3 space-y-2">
                {indicators.map((ind) => {
                  const latestVer = ind.provenance_json?.latest_verification;
                  const verCount = ind.provenance_json?.verification_history?.length ?? 0;
                  return (
                    <div
                      key={ind.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-100 bg-slate-50 px-3 py-2 text-xs"
                    >
                      <div className="space-y-0.5">
                        <div>
                          <span className="font-semibold text-slate-900">
                            {ind.protected_value}
                          </span>{" "}
                          <span className="text-slate-500">
                            ({ind.indicator_type} · {ind.source_type}: {ind.source_name} ·{" "}
                            confidence: {ind.confidence_level} · {ind.epistemic_class})
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-500">
                          Collected: {formatTimestamp(ind.collected_at)}
                          {ind.expires_at ? ` · Expires: ${formatTimestamp(ind.expires_at)}` : ""}
                          {latestVer
                            ? ` · Last review by ${latestVer.reviewer_email ?? "analyst"} (${latestVer.basis ?? "review"}: ${latestVer.reason ?? ""}) [${verCount} event(s)]`
                            : " · Unverified indicator (not confirmed fact)"}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={ind.verification_status} />
                        {isAnalystOrAdmin ? (
                          <>
                            <button
                              type="button"
                              onClick={() =>
                                void transitionIndicator(ind.id, "VERIFIED", ind.verification_status)
                              }
                              className="rounded border border-emerald-300 bg-white px-2 py-0.5 text-[11px] font-medium text-emerald-700 hover:bg-emerald-50"
                            >
                              Verify
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                void transitionIndicator(ind.id, "REJECTED", ind.verification_status)
                              }
                              className="rounded border border-rose-300 bg-white px-2 py-0.5 text-[11px] font-medium text-rose-700 hover:bg-rose-50"
                            >
                              Reject
                            </button>
                          </>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {traceContext.length > 0 ? (
              <div className="mt-4 border-t border-slate-100 pt-3">
                <h3 className="text-xs font-semibold text-slate-800">
                  TRACE Contextual Intelligence Relationships ({traceContext.length})
                </h3>
                <div className="mt-1 space-y-1">
                  {traceContext.map((r) => (
                    <div
                      key={r.id}
                      className="rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-700"
                    >
                      <strong>{r.relationship_type}</strong> ({r.classification}) ·{" "}
                      {r.source_name} · {r.verification_status}
                      {r.contradiction_detected ? " · [CONTRADICTION FLAGGED]" : ""}
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}
    </AppShell>
  );
}
