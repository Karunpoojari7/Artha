"use client";

import React, { useState } from "react";
import { AlertTriangle, ChevronRight, Landmark, Link2, ShieldAlert, Zap } from "lucide-react";
import type { ScamIndicator } from "./types";

function indicatorIcon(code: string, category: string) {
  const c = `${code} ${category}`.toLowerCase();
  if (c.includes("url") || c.includes("link") || c.includes("domain") || c.includes("idn")) {
    return <Link2 className="h-4 w-4 text-[#DC4C55]" />;
  }
  if (c.includes("bank") || c.includes("kyc") || c.includes("upi") || c.includes("impersonation")) {
    return <Landmark className="h-4 w-4 text-[#DC4C55]" />;
  }
  if (c.includes("urgency") || c.includes("pressure") || c.includes("fear")) {
    return <Zap className="h-4 w-4 text-[#E6A23C]" />;
  }
  return <ShieldAlert className="h-4 w-4 text-[#DC4C55]" />;
}

export function EvidenceItem({ indicator }: { indicator: ScamIndicator }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <li className="rounded-xl border border-[#DBEAFE] bg-white transition-colors hover:border-[#BFDBFE]">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        className="flex w-full items-center gap-3 p-3 text-left focus:outline-none focus:ring-2 focus:ring-[#0A58CA]/25 rounded-xl"
      >
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#FDF0F1]">
          {indicatorIcon(indicator.code, indicator.category)}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-xs font-bold text-[#0B1B3B]">{indicator.title}</p>
          <p className="mt-0.5 line-clamp-2 text-[11px] text-[#475569]">{indicator.evidence}</p>
        </div>
        <ChevronRight
          className={`h-4 w-4 shrink-0 text-[#64748B] transition-transform ${
            expanded ? "rotate-90" : ""
          }`}
        />
      </button>

      {expanded ? (
        <div className="border-t border-[#F1F5F9] bg-[#F8FBFF] px-3 py-2 text-[11px] text-[#475569] rounded-b-xl">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <span>
              <strong className="text-[#0B1B3B]">Rule:</strong>{" "}
              <code className="font-mono">{indicator.code}</code>
            </span>
            <span>
              <strong className="text-[#0B1B3B]">Severity:</strong>{" "}
              <span className="uppercase">{indicator.severity}</span>
            </span>
            <span>
              <strong className="text-[#0B1B3B]">Category:</strong> {indicator.category}
            </span>
            {indicator.rule_version ? (
              <span>
                <strong className="text-[#0B1B3B]">Version:</strong> {indicator.rule_version}
              </span>
            ) : null}
          </div>
          {indicator.severity.toLowerCase() === "high" ||
          indicator.severity.toLowerCase() === "critical" ? (
            <p className="mt-1 flex items-center gap-1 text-[#DC4C55]">
              <AlertTriangle className="h-3 w-3 shrink-0" />
              <span>Treat this signal as a strong warning until verified through official channels.</span>
            </p>
          ) : null}
        </div>
      ) : null}
    </li>
  );
}
