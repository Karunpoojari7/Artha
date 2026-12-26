"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, Info, ShieldAlert, ShieldCheck, ThumbsDown, ThumbsUp } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { EvidenceItem } from "./EvidenceItem";
import { RecommendedActionCard } from "./RecommendedActionCard";
import { RiskIndicator } from "./RiskIndicator";
import type { ScamScanResult } from "./types";

function bannerStyle(level: string, uncertaintyState: string) {
  if (uncertaintyState === "insufficient_evidence" || level === "inconclusive") {
    return {
      wrapper: "border-[#F5D7A1] bg-[#FEF7EB]",
      iconBg: "bg-[#E6A23C] text-white",
      title: "Inconclusive — Insufficient Evidence",
      icon: <AlertTriangle className="h-5 w-5" />,
    };
  }
  if (level === "critical" || level === "high") {
    return {
      wrapper: "border-[#F3C1C4] bg-[#FDF0F1]",
      iconBg: "bg-[#DC4C55] text-white",
      title: "Potential Scam Detected",
      icon: <ShieldAlert className="h-5 w-5" />,
    };
  }
  if (level === "medium") {
    return {
      wrapper: "border-[#F5D7A1] bg-[#FEF7EB]",
      iconBg: "bg-[#E6A23C] text-white",
      title: "Suspicious Indicators Found",
      icon: <AlertTriangle className="h-5 w-5" />,
    };
  }
  return {
    wrapper: "border-[#C1DAF5] bg-[#EEF5FC]",
    iconBg: "bg-[#0A58CA] text-white",
    title: "No Known Suspicious Indicators",
    icon: <ShieldCheck className="h-5 w-5" />,
  };
}

export function AnalysisResultCard({
  result,
  feedbackNotice,
  onFeedback,
}: {
  result: ScamScanResult;
  feedbackNotice: string | null;
  onFeedback: (label: "confirmed_scam" | "confirmed_safe" | "false_positive") => void;
}) {
  const banner = bannerStyle(result.risk_level, result.uncertainty_state);

  return (
    <section
      aria-label="Detection Result"
      className="rounded-2xl border border-[#DBEAFE] bg-white p-4 shadow-sm sm:p-5"
    >
      {/* Top Banner matching reference */}
      <div
        className={`flex flex-col justify-between gap-4 rounded-xl border p-4 sm:flex-row sm:items-center ${banner.wrapper}`}
      >
        <div className="flex items-start gap-3">
          <span
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl shadow-xs ${banner.iconBg}`}
          >
            {banner.icon}
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-extrabold text-[#0B1B3B]">{banner.title}</h3>
              {result.classification ? (
                <span className="rounded-md border border-[#CBD5E1] bg-white px-2 py-0.5 text-[10px] font-bold tracking-wide text-[#0B1B3B]">
                  {result.classification}
                </span>
              ) : null}
            </div>
            <p className="mt-0.5 text-xs text-[#334155]">{result.summary_explanation}</p>
          </div>
        </div>

        <RiskIndicator score={result.risk_score} level={result.risk_level} />
      </div>

      {/* Honest Uncertainty / Limitations */}
      {result.uncertainty_statement ? (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-[#DBEAFE] bg-[#F4F8FF] px-3.5 py-2.5 text-[11px] text-[#334155]">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#0A58CA]" />
          <p>
            <strong className="text-[#0B1B3B]">Limitations &amp; Uncertainty:</strong>{" "}
            {result.uncertainty_statement}
          </p>
        </div>
      ) : null}

      {/* Two-column Evidence + Recommended Action */}
      <div className="mt-4 grid gap-4 lg:grid-cols-12">
        <div className="space-y-2.5 lg:col-span-6">
          <h4 className="text-xs font-bold text-[#0B1B3B]">
            Detected Evidence ({result.indicators.length})
          </h4>
          {result.indicators.length === 0 ? (
            <div className="rounded-xl border border-[#DBEAFE] bg-[#F8FBFF] p-3 text-xs text-[#475569]">
              No deterministic scam indicators matched in this submission. Stay cautious and verify
              independently before acting.
            </div>
          ) : (
            <ul className="space-y-2">
              {result.indicators.map((ind, idx) => (
                <EvidenceItem key={`${ind.code}-${idx}`} indicator={ind} />
              ))}
            </ul>
          )}
        </div>

        <div className="lg:col-span-6">
          <RecommendedActionCard
            actions={result.recommended_actions}
            riskLevel={result.risk_level}
          />
        </div>
      </div>

      {/* Metadata + Feedback Footer */}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[#E2E8F0] pt-3 text-[11px] text-[#64748B]">
        <div>
          <span>Engine {result.model_info.engine_version}</span>
          <span> • Ruleset {result.model_info.ruleset_version}</span>
          <span> • ML {result.model_info.ml_status}</span>
          <span>
            {" "}
            • Threat Intel: {result.threat_intel_summary.status} ({result.threat_intel_summary.matches}{" "}
            matches)
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="secondary"
            onClick={() => onFeedback("confirmed_scam")}
          >
            <ThumbsUp className="h-3 w-3" />
            Confirm Scam
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => onFeedback("false_positive")}
          >
            <ThumbsDown className="h-3 w-3" />
            False Positive
          </Button>
        </div>
      </div>

      {feedbackNotice ? (
        <div className="mt-2 flex items-center gap-1.5 text-xs font-medium text-[#16A085]">
          <CheckCircle2 className="h-4 w-4" />
          <span>{feedbackNotice}</span>
        </div>
      ) : null}
    </section>
  );
}
