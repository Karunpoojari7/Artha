/**
 * Typed API helpers for ARTHA Model 2 — Transaction Anomaly Detection (/v1/anomalies/*).
 * Strictly wires existing backend endpoints; never fabricates scores or logs sensitive data.
 */

import { ApiError, apiRequest } from "@/lib/api";

export type AnomalyStatus =
  | "NORMAL"
  | "ANOMALOUS"
  | "HIGHLY_ANOMALOUS"
  | "INSUFFICIENT_DATA"
  | "ANALYSIS_UNAVAILABLE";

export type BaselineQuality = "INSUFFICIENT_DATA" | "BUILDING" | "READY" | "STALE";

export type AnomalyCategory =
  | "amount"
  | "frequency"
  | "beneficiary"
  | "timing"
  | "behavioral"
  | "relationship";

export type FeedbackVerdict = "expected_activity" | "suspicious" | "incorrect_context";

export interface AnomalyHealth {
  status: string;
  module: string;
  model_version: string;
  baseline_version: string;
  detection_mode: string;
}

export interface UserBaseline {
  id: string;
  user_id: string;
  scope_account_id: string | null;
  baseline_version: string;
  window_days: number;
  sample_count: number;
  baseline_status: BaselineQuality;
  median_amount_minor: number;
  mad_amount_minor: number;
  p90_amount_minor: number;
  avg_daily_tx_count: string | number;
  active_hours_histogram: Record<string, number>;
  channel_distribution: Record<string, number>;
  known_counterparties_count: number;
  last_transaction_at: string | null;
  computed_at: string;
}

export interface AnomalyIndicator {
  id: string;
  indicator_code: string;
  category: AnomalyCategory;
  severity: string;
  title: string;
  explanation: string;
  evidence_json: Record<string, unknown>;
  weight: number;
}

export interface AnomalyAnalysis {
  id: string;
  user_id: string;
  account_id: string;
  transaction_id: string;
  baseline_id: string | null;
  status: AnomalyStatus;
  anomaly_score: string | number | null;
  confidence_level: string;
  baseline_quality: BaselineQuality;
  detection_method: string;
  model_version: string;
  baseline_version: string;
  summary_explanation: string;
  limitations: string[];
  indicators: AnomalyIndicator[];
  created_at: string;
}

export interface AnomalyHistoryResponse {
  items: AnomalyAnalysis[];
  total: number;
  limit: number;
  offset: number;
}

export interface AnomalyFeedbackResponse {
  id: string;
  analysis_id: string;
  user_id: string;
  verdict: FeedbackVerdict;
  notes_redacted: string | null;
  created_at: string;
}

export function formatAnomalyApiError(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    if (err.status === 401) {
      return "Your session expired. Please sign in again.";
    }
    if (err.status === 403) {
      if (err.code === "CONSENT_REVOKED" || err.code === "CONSENT_REQUIRED") {
        return "Active financial data consent is required to analyze this account's transactions.";
      }
      return "You do not have permission to access this transaction or analysis.";
    }
    if (err.status === 429) {
      return "Rate limit reached for anomaly checks. Please wait a moment and try again.";
    }
    if (err.status === 503) {
      return "Anomaly rate-limiting or analysis service is temporarily unavailable.";
    }
    return err.message || fallback;
  }
  return fallback;
}

export function getAnomalyHealth(token?: string | null): Promise<AnomalyHealth> {
  return apiRequest<AnomalyHealth>("/anomalies/health", { token });
}

export function getAnomalyBaseline(
  token: string,
  accountId?: string | null
): Promise<UserBaseline> {
  const qs = accountId ? `?account_id=${encodeURIComponent(accountId)}` : "";
  return apiRequest<UserBaseline>(`/anomalies/baseline${qs}`, { token });
}

export function refreshAnomalyBaseline(
  token: string,
  opts: { account_id?: string | null; window_days?: number } = {}
): Promise<UserBaseline> {
  return apiRequest<UserBaseline>("/anomalies/baseline/refresh", {
    method: "POST",
    token,
    body: {
      account_id: opts.account_id ?? null,
      window_days: opts.window_days ?? 90,
    },
  });
}

export function analyzeTransactionAnomaly(
  token: string,
  payload: { transaction_id: string; scope?: "account" | "user"; refresh_baseline?: boolean }
): Promise<AnomalyAnalysis> {
  return apiRequest<AnomalyAnalysis>("/anomalies/analyze", {
    method: "POST",
    token,
    body: {
      transaction_id: payload.transaction_id,
      scope: payload.scope ?? "account",
      refresh_baseline: payload.refresh_baseline ?? true,
    },
  });
}

export function listAnomalyHistory(
  token: string,
  limit = 50,
  offset = 0
): Promise<AnomalyHistoryResponse> {
  return apiRequest<AnomalyHistoryResponse>(
    `/anomalies/history?limit=${limit}&offset=${offset}`,
    { token }
  );
}

export function getAnomalyDetail(token: string, analysisId: string): Promise<AnomalyAnalysis> {
  return apiRequest<AnomalyAnalysis>(`/anomalies/${encodeURIComponent(analysisId)}`, {
    token,
  });
}

export function submitAnomalyFeedback(
  token: string,
  analysisId: string,
  payload: { verdict: FeedbackVerdict; notes?: string }
): Promise<AnomalyFeedbackResponse> {
  return apiRequest<AnomalyFeedbackResponse>(
    `/anomalies/${encodeURIComponent(analysisId)}/feedback`,
    {
      method: "POST",
      token,
      body: payload,
    }
  );
}
