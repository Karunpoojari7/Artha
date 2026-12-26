"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Cpu, GraduationCap, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AboutResultCard } from "@/components/scam-detector/AboutResultCard";
import { AnalysisLoadingState } from "@/components/scam-detector/AnalysisLoadingState";
import { AnalysisResultCard } from "@/components/scam-detector/AnalysisResultCard";
import { RecentScanList } from "@/components/scam-detector/RecentScanList";
import { ScamCheckerInput } from "@/components/scam-detector/ScamCheckerInput";
import type {
  CheckerTab,
  ScamHistoryItem,
  ScamScanResult,
} from "@/components/scam-detector/types";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

interface ModuleHealth {
  status: string;
  engine_version: string;
  ruleset_version: string;
  ml_status: string;
  threat_intel_enabled: boolean;
  retention_days: number;
}

export default function ScamDetectorPage() {
  const { accessToken } = useAuth();
  const [activeTab, setActiveTab] = useState<CheckerTab>("message");
  const [urlInput, setUrlInput] = useState("");
  const [messageInput, setMessageInput] = useState("");
  const [emailInput, setEmailInput] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ScamScanResult | null>(null);
  const [history, setHistory] = useState<ScamHistoryItem[]>([]);
  const [showAllHistory, setShowAllHistory] = useState(false);
  const [feedbackNotice, setFeedbackNotice] = useState<string | null>(null);
  const [health, setHealth] = useState<ModuleHealth | null>(null);

  const loadHistory = useCallback(async () => {
    if (!accessToken) return;
    try {
      const res = await apiRequest<{ items: ScamHistoryItem[] }>(
        "/scam-analysis/history?limit=15",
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
    apiRequest<{ items: ScamHistoryItem[] }>("/scam-analysis/history?limit=15", {
      token: accessToken,
    })
      .then((res) => {
        if (!cancelled) setHistory(res.items ?? []);
      })
      .catch(() => {
        // Non-blocking history load
      });
    apiRequest<ModuleHealth>("/scam-analysis/health", { token: accessToken })
      .then((h) => {
        if (!cancelled) setHealth(h);
      })
      .catch(() => {
        // Non-blocking health load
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
      if (activeTab === "url") {
        res = await apiRequest<ScamScanResult>("/scam-analysis/url", {
          method: "POST",
          token: accessToken,
          body: {
            url: urlInput.trim(),
            context_source: "manual_input",
            include_threat_intel: true,
          },
        });
      } else {
        const text = activeTab === "message" ? messageInput.trim() : emailInput.trim();
        res = await apiRequest<ScamScanResult>("/scam-analysis/message", {
          method: "POST",
          token: accessToken,
          body: {
            message_text: text,
            channel: activeTab === "email" ? "email" : "sms",
            include_threat_intel: true,
          },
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

  const handleSelectHistory = async (scanId: string) => {
    if (!accessToken) return;
    setError(null);
    setFeedbackNotice(null);
    try {
      const detail = await apiRequest<ScamScanResult>(`/scam-analysis/scans/${scanId}`, {
        token: accessToken,
      });
      setResult(detail);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to load selected scan details."
      );
    }
  };

  const handleFeedback = async (
    label: "confirmed_scam" | "confirmed_safe" | "false_positive"
  ) => {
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

  const modeLabel =
    activeTab === "url"
      ? "website URL"
      : activeTab === "message"
        ? "message / SMS"
        : "email content";

  return (
    <AppShell title="Scam Checker" breadcrumb="Model 1">
      <div className="mb-5">
        <h2 className="text-2xl font-extrabold tracking-tight text-[#0B1B3B]">
          Scam Checker
        </h2>
        <p className="mt-1 text-sm text-[#475569]">
          Analyse a website URL, message, or email content for potential financial fraud.
        </p>
      </div>

      {/* Main 12-col Reference Layout: 8-col Primary Workspace + 4-col Right Sidebar */}
      <div className="grid gap-5 xl:grid-cols-12">
        <div className="space-y-5 xl:col-span-8">
          <ScamCheckerInput
            activeTab={activeTab}
            onTabChange={(t) => {
              setActiveTab(t);
              setError(null);
            }}
            urlInput={urlInput}
            onUrlChange={setUrlInput}
            messageInput={messageInput}
            onMessageChange={setMessageInput}
            emailInput={emailInput}
            onEmailChange={setEmailInput}
            submitting={submitting}
            error={error}
            onSubmit={(e) => void handleAnalyze(e)}
          />

          {submitting ? (
            <AnalysisLoadingState modeLabel={modeLabel} />
          ) : result ? (
            <AnalysisResultCard
              result={result}
              feedbackNotice={feedbackNotice}
              onFeedback={(lbl) => void handleFeedback(lbl)}
            />
          ) : (
            <section className="rounded-2xl border border-[#DBEAFE] bg-white p-5 shadow-sm">
              <div className="flex items-start gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#EEF5FF] text-[#0A58CA]">
                  <ShieldCheck className="h-5 w-5" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-[#0B1B3B]">
                    Ready to Inspect Links &amp; Messages
                  </h3>
                  <p className="mt-1 text-xs leading-relaxed text-[#475569]">
                    Paste a suspicious URL, SMS, WhatsApp text, or email above—or choose one of
                    the synthetic examples—to inspect indicators, risk category, and safe next
                    actions.
                  </p>
                </div>
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-[#DBEAFE] bg-[#F4F8FF] p-3 text-xs">
                  <p className="font-semibold text-[#0B1B3B]">Offline URL Analysis</p>
                  <p className="mt-0.5 text-[11px] text-[#475569]">
                    Links are never fetched from the server.
                  </p>
                </div>
                <div className="rounded-xl border border-[#DBEAFE] bg-[#F4F8FF] p-3 text-xs">
                  <p className="font-semibold text-[#0B1B3B]">Automatic Redaction</p>
                  <p className="mt-0.5 text-[11px] text-[#475569]">
                    OTPs, PANs, and account numbers are masked before storage.
                  </p>
                </div>
                <div className="rounded-xl border border-[#DBEAFE] bg-[#F4F8FF] p-3 text-xs">
                  <p className="font-semibold text-[#0B1B3B]">Explainable Evidence</p>
                  <p className="mt-0.5 text-[11px] text-[#475569]">
                    Every warning cites concrete rules and uncertainty.
                  </p>
                </div>
              </div>
            </section>
          )}
        </div>

        {/* Right Sidebar */}
        <aside className="space-y-5 xl:col-span-4">
          <RecentScanList
            items={history}
            selectedScanId={result?.scan_id}
            onSelectScan={(id) => void handleSelectHistory(id)}
            showAll={showAllHistory}
            onToggleShowAll={() => setShowAllHistory((v) => !v)}
          />

          <AboutResultCard />

          {/* Live Model Status + Fraud Education summary cards */}
          <section className="rounded-2xl border border-[#DBEAFE] bg-white p-4 shadow-sm">
            <div className="flex items-center gap-2">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#EEF5FF] text-[#0A58CA]">
                <Cpu className="h-4 w-4" />
              </span>
              <h3 className="text-sm font-bold text-[#0B1B3B]">Model Status</h3>
            </div>
            <div className="mt-2.5 space-y-1 text-xs text-[#475569]">
              <p>
                Engine:{" "}
                <strong className="text-[#0B1B3B]">
                  {health?.engine_version ?? "model1-v1"}
                </strong>
              </p>
              <p>
                ML Classifiers:{" "}
                <strong className="text-[#16A085]">{health?.ml_status ?? "ready"}</strong>
              </p>
              <p>
                Retention:{" "}
                <strong className="text-[#0B1B3B]">
                  {health?.retention_days ?? 30} days
                </strong>
              </p>
            </div>
          </section>

          <section className="rounded-2xl border border-[#DBEAFE] bg-white p-4 shadow-sm">
            <div className="flex items-center gap-2">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#E8F8F5] text-[#16A085]">
                <GraduationCap className="h-4 w-4" />
              </span>
              <h3 className="text-sm font-bold text-[#0B1B3B]">Fraud Awareness</h3>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-[#475569]">
              Banks never ask for OTPs, UPI PINs, or KYC updates via unverified links. Call{" "}
              <strong className="text-[#0B1B3B]">1930</strong> or visit{" "}
              <strong className="text-[#0B1B3B]">cybercrime.gov.in</strong> to report fraud.
            </p>
          </section>
        </aside>
      </div>
    </AppShell>
  );
}
