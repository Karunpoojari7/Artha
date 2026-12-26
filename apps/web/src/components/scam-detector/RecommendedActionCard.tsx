"use client";

import React from "react";
import { CheckCircle2, ShieldCheck } from "lucide-react";
import type { RecommendedAction } from "./types";

export function RecommendedActionCard({
  actions,
  riskLevel,
}: {
  actions: RecommendedAction[];
  riskLevel: string;
}) {
  const isElevated = ["high", "critical"].includes(riskLevel.toLowerCase());

  return (
    <div className="rounded-xl border border-[#A3E4D7] bg-[#E8F8F5] p-4">
      <div className="flex items-center gap-2">
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#16A085] text-white">
          <ShieldCheck className="h-3.5 w-3.5" />
        </span>
        <h4 className="text-xs font-bold text-[#0B1B3B]">Recommended Action</h4>
      </div>

      <ul className="mt-3 space-y-2.5">
        {actions.map((act) => (
          <li key={act.action_code} className="flex items-start gap-2 text-xs text-[#102344]">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#16A085]" />
            <div>
              <p className="font-semibold">{act.label}</p>
              <p className="mt-0.5 text-[11px] text-[#334155]">{act.details}</p>
            </div>
          </li>
        ))}
        {isElevated ? (
          <li className="flex items-start gap-2 text-xs text-[#102344]">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#16A085]" />
            <div>
              <p className="font-semibold">
                Report the incident to Cyber Crime Helpline (1930) or cybercrime.gov.in
              </p>
              <p className="mt-0.5 text-[11px] text-[#334155]">
                Contact your bank immediately if any OTP, PIN, or payment detail was shared.
              </p>
            </div>
          </li>
        ) : null}
      </ul>
    </div>
  );
}
