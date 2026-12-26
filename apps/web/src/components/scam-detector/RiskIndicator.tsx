"use client";

import React from "react";
import { Info } from "lucide-react";
import { RiskBadge } from "./RiskBadge";

function barColor(level: string): string {
  switch (level.toLowerCase()) {
    case "critical":
    case "high":
      return "bg-[#DC4C55]";
    case "medium":
    case "inconclusive":
      return "bg-[#E6A23C]";
    default:
      return "bg-[#0A58CA]";
  }
}

export function RiskIndicator({
  score,
  level,
}: {
  score: number;
  level: string;
}) {
  const clamped = Math.max(0, Math.min(100, Math.round(score)));

  return (
    <div className="flex flex-wrap items-center gap-3">
      <div>
        <div className="flex items-center gap-1 text-[11px] font-medium text-[#475569]">
          <span>Risk Score</span>
          <span title="Derived from backend rule evidence, ML classifier signals, and threat intelligence.">
            <Info className="h-3 w-3 text-[#64748B]" />
          </span>
        </div>
        <div className="mt-0.5 flex items-baseline gap-1 tabular-nums">
          <span className="text-2xl font-extrabold text-[#0B1B3B]">{clamped}</span>
          <span className="text-xs font-semibold text-[#64748B]">/ 100</span>
        </div>
        <div className="mt-1 h-1.5 w-28 overflow-hidden rounded-full bg-[#E2E8F0]">
          <div
            className={`h-full rounded-full transition-all ${barColor(level)}`}
            style={{ width: `${clamped}%` }}
          />
        </div>
      </div>

      <RiskBadge level={level} />
    </div>
  );
}
