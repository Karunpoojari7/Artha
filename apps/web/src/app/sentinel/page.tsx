"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";

interface AssessmentItem {
  id: string;
  transaction_id: string;
  score: number;
  risk_level: string;
  score_type: string;
  detection_method: string;
  engine_version?: string;
  feature_version?: string;
  model_version?: string | null;
  explanation?: string;
  limitations?: string[];
  findings?: Array<{
    rule_id: string;
    rule_version?: string;
    description?: string;
    score_contribution?: number;
  }>;
}

interface RuleItem {
  rule_id: string;
  version: string;
  category: string;
  description: string;
}

export default function SentinelPage() {
  const { accessToken, user } = useAuth();
  const [assessments, setAssessments] = useState<AssessmentItem[]>([]);
  const [selected, setSelected] = useState<AssessmentItem | null>(null);
  const [rules, setRules] = useState<RuleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modelMsg, setModelMsg] = useState<string | null>(null);
  const [modelVersion, setModelVersion] = useState("iforest-v1");

  const isAnalystOrAdmin = ["analyst", "admin"].includes(
    (user?.role ?? "").toLowerCase()
  );

  const loadSentinel = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [aRes, rRes] = await Promise.all([
        apiRequest<{ items?: AssessmentItem[] } | AssessmentItem[]>(
          "/risk/assessments",
          { token: accessToken }
        ),
        apiRequest<{ rules?: RuleItem[]; items?: RuleItem[] } | RuleItem[]>(
          "/risk/rules",
          { token: accessToken }
        ),
      ]);
      setAssessments(Array.isArray(aRes) ? aRes : (aRes.items ?? []));
      setRules(
        Array.isArray(rRes) ? rRes : (rRes.rules ?? rRes.items ?? [])
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load SENTINEL assessments."
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadSentinel();
    });
  }, [loadSentinel]);

  const trainBaseline = async () => {
    if (!accessToken) return;
    setModelMsg(null);
    try {
      await apiRequest("/risk/models/train-baseline", {
        method: "POST",
        token: accessToken,
        body: {
          model_version: modelVersion,
          random_seed: 42,
          sample_count: 100,
        },
      });
      setModelMsg(`Trained synthetic baseline model '${modelVersion}'.`);
    } catch (err) {
      setModelMsg(
        err instanceof ApiError ? err.message : "Model training failed."
      );
    }
  };

  const activateModel = async () => {
    if (!accessToken) return;
    setModelMsg(null);
    try {
      await apiRequest(`/risk/models/${encodeURIComponent(modelVersion)}/activate`, {
        method: "POST",
        token: accessToken,
      });
      setModelMsg(`Activated model '${modelVersion}'.`);
    } catch (err) {
      setModelMsg(
        err instanceof ApiError ? err.message : "Model activation failed."
      );
    }
  };

  return (
    <AppShell title="SENTINEL Risk Workspace" breadcrumb="SENTINEL Risk">
      <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50/70 px-4 py-2.5 text-xs text-amber-900">
        <strong>Advisory Score Notice:</strong> SENTINEL risk scores are
        explainable heuristic indicators derived from deterministic rules and
        Isolation Forest anomaly signals. They are not calibrated probabilities
        of fraud.
      </div>

      {isAnalystOrAdmin ? (
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4">
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
              Analyst / Admin Model Governance
            </h2>
            <p className="text-[11px] text-slate-500">
              Train and activate synthetic baseline Isolation Forest artifacts.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={modelVersion}
              onChange={(e) => setModelVersion(e.target.value)}
              className="rounded border border-slate-300 px-2.5 py-1 text-xs"
              aria-label="Model version"
            />
            <button
              type="button"
              onClick={() => void trainBaseline()}
              className="rounded bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800"
            >
              Train Baseline
            </button>
            <button
              type="button"
              onClick={() => void activateModel()}
              className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Activate Model
            </button>
          </div>
          {modelMsg ? (
            <p className="w-full text-xs text-blue-800">{modelMsg}</p>
          ) : null}
        </div>
      ) : null}

      {loading ? (
        <LoadingState message="Loading SENTINEL risk assessments..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadSentinel()} />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-6">
            {assessments.length === 0 ? (
              <EmptyState
                title="No assessments found"
                description="Run a SENTINEL assessment from the Transactions explorer."
              />
            ) : (
              <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-3 py-2.5 font-medium">Transaction</th>
                      <th className="px-3 py-2.5 font-medium">Score</th>
                      <th className="px-3 py-2.5 font-medium">Level</th>
                      <th className="px-3 py-2.5 font-medium">Method</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {assessments.map((a) => (
                      <tr
                        key={a.id}
                        onClick={() => setSelected(a)}
                        className={`cursor-pointer hover:bg-slate-50 ${
                          selected?.id === a.id ? "bg-blue-50/50" : ""
                        }`}
                      >
                        <td className="px-3 py-2.5 font-mono text-[11px] text-slate-700">
                          {a.transaction_id.slice(0, 14)}...
                        </td>
                        <td className="px-3 py-2.5 font-semibold tabular-nums">
                          {a.score}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge value={a.risk_level} />
                        </td>
                        <td className="px-3 py-2.5 text-slate-600">
                          {a.detection_method}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="space-y-4 lg:col-span-6">
            {selected ? (
              <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 text-xs">
                <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                  <h2 className="text-sm font-semibold text-slate-900">
                    Assessment Explanation
                  </h2>
                  <StatusBadge value={selected.risk_level} />
                </div>
                <p className="text-slate-700">
                  {selected.explanation ?? "No narrative explanation provided."}
                </p>
                <div className="grid grid-cols-2 gap-2 rounded bg-slate-50 p-2.5 text-[11px] text-slate-600">
                  <span>Score Type: {selected.score_type}</span>
                  <span>Engine: {selected.engine_version ?? "—"}</span>
                  <span>Features: {selected.feature_version ?? "—"}</span>
                  <span>Model: {selected.model_version ?? "Rules-only"}</span>
                </div>
                {selected.findings && selected.findings.length > 0 ? (
                  <div>
                    <h3 className="font-semibold text-slate-700">
                      Rule Findings ({selected.findings.length})
                    </h3>
                    <ul className="mt-1.5 space-y-1">
                      {selected.findings.map((f, idx) => (
                        <li
                          key={idx}
                          className="rounded border border-slate-100 bg-slate-50 p-2"
                        >
                          <span className="font-mono font-semibold text-slate-800">
                            {f.rule_id}
                          </span>{" "}
                          {f.description ? `— ${f.description}` : ""}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>
            ) : (
              <EmptyState
                title="Select a risk assessment"
                description="Inspect rule findings, engine/model versions, and advisory explanations."
              />
            )}

            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Active Detection Rules ({rules.length})
              </h3>
              <ul className="mt-2 max-h-48 space-y-1.5 overflow-y-auto text-xs">
                {rules.map((r) => (
                  <li
                    key={r.rule_id}
                    className="rounded border border-slate-100 bg-slate-50 p-2"
                  >
                    <span className="font-mono font-semibold text-slate-800">
                      {r.rule_id}
                    </span>{" "}
                    <span className="text-slate-500">({r.version})</span>
                    <p className="mt-0.5 text-slate-600">{r.description}</p>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
