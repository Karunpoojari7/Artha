"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Link2,
  MessageSquareWarning,
  ShieldAlert,
  ShieldCheck,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PageHeader } from "@/components/layout/PageHeader";
import { Alert } from "@/components/ui/Alert";
import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { SelectInput, TextInput } from "@/components/ui/Input";
import { DataTableShell } from "@/components/ui/Table";
import { Tabs } from "@/components/ui/Tabs";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatTimestamp } from "@/lib/format";

interface ScamIndicator {
  code: string;
  category: string;
  severity: string;
  title: string;
  evidence: string;
  weight: number;
}

interface RecommendedAction {
  priority: number;
  action_code: string;
  label: string;
  details: string;
}

interface ScamScanResult {
  scan_id: string;
  scan_type: "url" | "message" | "combined";
  created_at: string;
  normalized_url?: {
    scheme: string;
    ascii_host: string;
    unicode_host: string;
    is_idn: boolean;
    path_redacted: string;
    url_fingerprint: string;
  } | null;
  redacted_preview?: string | null;
  risk_score: number;
  risk_level: "low" | "medium" | "high" | "critical" | "inconclusive";
  confidence: number;
  uncertainty_state: string;
  uncertainty_statement?: string;
  scam_category: string;
  indicators: ScamIndicator[];
  extracted_observables: {
    indicator_type: string;
    masked_value: string;
    fingerprint: string;
  }[];
  threat_intel_summary: {
    checked: boolean;
    status: string;
    matches: number;
    provider_ids: string[];
    is_synthetic: boolean;
  };
  summary_explanation: string;
  recommended_actions: RecommendedAction[];
  model_info: {
    engine_version: string;
    ruleset_version: string;
    url_model_version?: string | null;
    message_model_version?: string | null;
    ml_status: string;
  };
}

interface HistoryItem {
  scan_id: string;
  scan_type: string;
  normalized_host?: string | null;
  redacted_preview?: string | null;
  risk_score: number;
  risk_level: string;
  confidence: number;
  uncertainty_state: string;
  scam_category: string;
  created_at: string;
}

function levelTone(level: string): BadgeTone {
  switch (level.toLowerCase()) {
    case "critical":
    case "high":
      return "critical";
    case "medium":
    case "inconclusive":
      return "warning";
    case "low":
      return "info";
    default:
      return "neutral";
  }
}

function levelLabel(level: string): string {
  if (level.toLowerCase() === "low") {
    return "NO KNOWN INDICATORS";
  }
  return level.toUpperCase();
}

export default function ScamDetectorPage() {
  const { accessToken } = useAuth();
  const [mode, setMode] = useState<"url" | "message">("url");
  const [urlInput, setUrlInput] = useState("");
  const [messageInput, setMessageInput] = useState("");
  const [channel, setChannel] = useState("sms");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ScamScanResult | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [feedbackNotice, setFeedbackNotice] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    if (!accessToken) return;
    try {
      const res = await apiRequest<{ items: HistoryItem[] }>(
        "/scam-analysis/history?limit=10",
        { token: accessToken }
      );
      setHistory(res.items ?? []);
    } catch {
      // Non-blocking history load
    }
  }, [accessToken]);

  useEffect(() => {
    if (!accessToken) return;
    let cancelled = false;
    apiRequest<{ items: HistoryItem[] }>("/scam-analysis/history?limit=10", {
      token: accessToken,
    })
      .then((res) => {
        if (!cancelled) setHistory(res.items ?? []);
      })
      .catch(() => {
        // Non-blocking history load
      });
    return () => {
      cancelled = true;
    };
  }, [accessToken]);

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || submitting) return;
    setError(null);
    setFeedbackNotice(null);
    setSubmitting(true);
    try {
      let res: ScamScanResult;
      if (mode === "url") {
        res = await apiRequest<ScamScanResult>("/scam-analysis/url", {
          method: "POST",
          token: accessToken,
          body: { url: urlInput.trim(), context_source: "manual_input", include_threat_intel: true },
        });
      } else {
        res = await apiRequest<ScamScanResult>("/scam-analysis/message", {
          method: "POST",
          token: accessToken,
          body: { message_text: messageInput.trim(), channel, include_threat_intel: true },
        });
      }
      setResult(res);
      await loadHistory();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to complete scam analysis."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleFeedback = async (label: "confirmed_scam" | "confirmed_safe" | "false_positive") => {
    if (!accessToken || !result) return;
    setFeedbackNotice(null);
    try {
      await apiRequest("/scam-analysis/feedback", {
        method: "POST",
        token: accessToken,
        body: { scan_id: result.scan_id, label },
      });
      setFeedbackNotice(`Feedback recorded (${label.replace("_", " ")}).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to submit feedback.");
    }
  };

  return (
    <AppShell title="Scam Detector (Model 1)" breadcrumb="Scam Detection">
      <PageHeader
        title="URL & Digital Message Scam Detection"
        description="Analyse suspicious links, SMS, WhatsApp, and emails offline without fetching untrusted URLs or storing raw OTPs/PINs."
      />

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Input Form */}
        <div className="space-y-4 lg:col-span-5">
          <Card>
            <CardHeader
              title="Submit Content for Inspection"
              subtitle="URLs are parsed offline; sensitive OTPs/PAN/account numbers are masked automatically."
            />
            <CardBody className="space-y-4">
              <Tabs
                activeId={mode}
                onChange={(id) => {
                  setMode(id as "url" | "message");
                  setError(null);
                }}
                items={[
                  { id: "url", label: "Suspicious URL", icon: <Link2 className="h-3.5 w-3.5" /> },
                  {
                    id: "message",
                    label: "Message / SMS",
                    icon: <MessageSquareWarning className="h-3.5 w-3.5" />,
                  },
                ]}
              />

              <form onSubmit={(e) => void handleAnalyze(e)} className="space-y-4">
                {mode === "url" ? (
                  <TextInput
                    id="scam-url-input"
                    label="Suspicious URL"
                    placeholder="https://example-kyc-verify.com/login"
                    value={urlInput}
                    onChange={(e) => setUrlInput(e.target.value)}
                    helper="Never share passwords or banking PINs inside URLs."
                    required
                  />
                ) : (
                  <>
                    <SelectInput
                      id="scam-channel-select"
                      label="Message Channel"
                      value={channel}
                      onChange={(e) => setChannel(e.target.value)}
                    >
                      <option value="sms">SMS</option>
                      <option value="whatsapp">WhatsApp</option>
                      <option value="email">Email</option>
                      <option value="telegram">Telegram</option>
                      <option value="other">Other</option>
                    </SelectInput>
                    <div className="space-y-1">
                      <label
                        htmlFor="scam-message-input"
                        className="block text-xs font-medium text-[var(--artha-navy)]"
                      >
                        Suspicious Message Text
                      </label>
                      <textarea
                        id="scam-message-input"
                        rows={5}
                        value={messageInput}
                        onChange={(e) => setMessageInput(e.target.value)}
                        placeholder="Paste the suspicious SMS, WhatsApp message, or email text..."
                        className="block w-full rounded-lg border border-[var(--artha-border)] bg-[var(--artha-surface)] px-3 py-2 text-sm text-[var(--artha-navy)] placeholder:text-[var(--artha-text-muted)] focus:border-[var(--artha-accent)] focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20"
                        required
                      />
                    </div>
                  </>
                )}

                {error ? (
                  <Alert variant="critical" title="Analysis Error">
                    {error}
                  </Alert>
                ) : null}

                <Button type="submit" loading={submitting} className="w-full">
                  {submitting ? "Analysing..." : "Run Scam Analysis"}
                </Button>
              </form>
            </CardBody>
          </Card>
        </div>

        {/* Right: Evidence-Based Result */}
        <div className="space-y-4 lg:col-span-7">
          {result ? (
            <Card>
              <CardHeader
                title="Evidence-Based Risk Assessment"
                subtitle={`Engine ${result.model_info.engine_version} • Confidence ${Math.round(result.confidence * 100)}%`}
                action={
                  <Badge tone={levelTone(result.risk_level)}>
                    {levelLabel(result.risk_level)} ({result.risk_score}/100)
                  </Badge>
                }
              />
              <CardBody className="space-y-4 text-xs">
                <Alert
                  variant={
                    result.risk_level === "critical" || result.risk_level === "high"
                      ? "critical"
                      : result.risk_level === "medium" || result.risk_level === "inconclusive"
                        ? "warning"
                        : "info"
                  }
                  title={
                    result.uncertainty_state === "insufficient_evidence"
                      ? "Inconclusive Result — Insufficient Evidence"
                      : result.risk_level === "low"
                        ? "No known suspicious indicators detected"
                        : `Category: ${result.scam_category}`
                  }
                >
                  {result.summary_explanation}
                </Alert>

                {result.uncertainty_statement ? (
                  <div className="rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] p-3 text-[11px] text-[var(--artha-slate-blue)]">
                    <span className="font-semibold text-[var(--artha-navy)]">
                      Limitations &amp; Uncertainty:{" "}
                    </span>
                    {result.uncertainty_statement}
                  </div>
                ) : null}

                {result.normalized_url ? (
                  <div className="rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] p-3">
                    <p className="font-semibold text-[var(--artha-navy)]">
                      Canonical Host: <code className="font-mono">{result.normalized_url.ascii_host}</code>
                    </p>
                    <p className="mt-0.5 text-[11px] text-[var(--artha-text-muted)]">
                      Threat Intel: {result.threat_intel_summary.status} ({result.threat_intel_summary.matches} matches
                      {result.threat_intel_summary.is_synthetic ? ", synthetic feed" : ""})
                    </p>
                  </div>
                ) : null}

                <div>
                  <h3 className="mb-2 font-semibold text-[var(--artha-navy)]">
                    Detected Indicators ({result.indicators.length})
                  </h3>
                  {result.indicators.length === 0 ? (
                    <p className="text-[var(--artha-text-muted)]">
                      No deterministic scam indicators matched.
                    </p>
                  ) : (
                    <ul className="space-y-2">
                      {result.indicators.map((ind, idx) => (
                        <li
                          key={`${ind.code}-${idx}`}
                          className="rounded-xl border border-[var(--artha-border)] bg-[var(--artha-surface)] p-2.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-[var(--artha-navy)]">
                              {ind.title}
                            </span>
                            <Badge tone={levelTone(ind.severity)}>{ind.severity.toUpperCase()}</Badge>
                          </div>
                          <p className="mt-1 text-[11px] text-[var(--artha-text-muted)]">
                            {ind.evidence}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <h3 className="mb-2 font-semibold text-[var(--artha-navy)]">
                    Recommended Safe Next Actions
                  </h3>
                  <ul className="space-y-2">
                    {result.recommended_actions.map((act) => (
                      <li
                        key={act.action_code}
                        className="flex items-start gap-2 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-primary)]/40 p-2.5"
                      >
                        {result.risk_level === "critical" || result.risk_level === "high" ? (
                          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[var(--artha-critical)]" />
                        ) : result.risk_level === "inconclusive" ? (
                          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--artha-warning)]" />
                        ) : (
                          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[var(--artha-accent)]" />
                        )}
                        <div>
                          <p className="font-semibold text-[var(--artha-navy)]">{act.label}</p>
                          <p className="mt-0.5 text-[11px] text-[var(--artha-text-muted)]">
                            {act.details}
                          </p>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--artha-border)] pt-3">
                  <span className="text-[11px] text-[var(--artha-text-muted)]">
                    Was this assessment accurate?
                  </span>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void handleFeedback("confirmed_scam")}
                    >
                      <ThumbsUp className="h-3 w-3" />
                      Confirm Scam
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void handleFeedback("false_positive")}
                    >
                      <ThumbsDown className="h-3 w-3" />
                      False Positive
                    </Button>
                  </div>
                </div>
                {feedbackNotice ? (
                  <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--artha-success)]">
                    <CheckCircle2 className="h-4 w-4" />
                    <span>{feedbackNotice}</span>
                  </div>
                ) : null}
              </CardBody>
            </Card>
          ) : (
            <Card>
              <CardHeader
                title="How ARTHA Model 1 Protects You"
                subtitle="Offline lexical, indicator, and ML inspection with honest uncertainty."
              />
              <CardBody className="space-y-2 text-xs text-[var(--artha-text-muted)]">
                <p>• Submitted URLs are never blindly fetched from the server.</p>
                <p>• Sensitive OTPs, PANs, Aadhaar numbers, and account numbers are redacted before storage.</p>
                <p>• Every warning cites concrete indicators and safe next steps.</p>
              </CardBody>
            </Card>
          )}
        </div>
      </div>

      {/* Recent User Scan History */}
      <div className="mt-6">
        <Card>
          <CardHeader
            title="Your Recent Scam Scans"
            subtitle="Scoped strictly to your authenticated ARTHA account."
          />
          <CardBody>
            {history.length === 0 ? (
              <p className="text-xs text-[var(--artha-text-muted)]">No scans recorded yet.</p>
            ) : (
              <DataTableShell>
                <thead className="bg-[var(--artha-bg-supporting)] text-xs text-[var(--artha-navy)]">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold">Type</th>
                    <th className="px-4 py-2.5 font-semibold">Target / Redacted Preview</th>
                    <th className="px-4 py-2.5 font-semibold">Risk</th>
                    <th className="px-4 py-2.5 font-semibold">Category</th>
                    <th className="px-4 py-2.5 font-semibold">Scanned</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--artha-border)] text-xs">
                  {history.map((item) => (
                    <tr key={item.scan_id} className="hover:bg-[var(--artha-bg-supporting)]/60">
                      <td className="px-4 py-2.5 font-medium uppercase">{item.scan_type}</td>
                      <td className="max-w-xs truncate px-4 py-2.5 text-[var(--artha-slate-blue)]">
                        {item.normalized_host || item.redacted_preview || "—"}
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge tone={levelTone(item.risk_level)}>
                          {levelLabel(item.risk_level)} ({item.risk_score})
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5">{item.scam_category}</td>
                      <td className="px-4 py-2.5 text-[var(--artha-text-muted)]">
                        {formatTimestamp(item.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </DataTableShell>
            )}
          </CardBody>
        </Card>
      </div>
    </AppShell>
  );
}
