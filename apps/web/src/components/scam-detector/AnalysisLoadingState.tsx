"use client";

import React from "react";
import { Loader2, ShieldCheck } from "lucide-react";

export function AnalysisLoadingState({ modeLabel }: { modeLabel: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-2xl border border-[#DBEAFE] bg-white p-6 shadow-sm"
    >
      <div className="flex items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#EEF5FF] text-[#0A58CA]">
          <Loader2 className="h-5 w-5 animate-spin" />
        </div>
        <div>
          <p className="text-sm font-semibold text-[#0B1B3B]">
            Analysing {modeLabel} with ARTHA Model 1...
          </p>
          <p className="mt-0.5 text-xs text-[#475569]">
            Running offline lexical rules, redaction, ML baseline, and threat-intelligence checks.
          </p>
        </div>
      </div>
      <div className="mt-4 flex items-center gap-2 rounded-xl border border-[#DBEAFE] bg-[#F4F8FF] px-3 py-2 text-[11px] text-[#475569]">
        <ShieldCheck className="h-4 w-4 shrink-0 text-[#0A58CA]" />
        <span>Submitted URLs are never fetched blindly from the server.</span>
      </div>
    </div>
  );
}
