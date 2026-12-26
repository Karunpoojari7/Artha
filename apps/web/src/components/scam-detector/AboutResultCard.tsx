"use client";

import React from "react";
import { Info } from "lucide-react";

export function AboutResultCard() {
  return (
    <section
      aria-label="About This Result"
      className="rounded-2xl border border-[#DBEAFE] bg-white p-4 shadow-sm"
    >
      <div className="flex items-center gap-2">
        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#EEF5FF] text-[#0A58CA]">
          <Info className="h-4 w-4" />
        </span>
        <h3 className="text-sm font-bold text-[#0B1B3B]">About This Result</h3>
      </div>

      <div className="mt-3 space-y-2.5 text-xs leading-relaxed text-[#475569]">
        <p>
          <span className="font-semibold text-[#0B1B3B]">
            &ldquo;No known suspicious indicators detected&rdquo;
          </span>{" "}
          means our current checks did not find common scam patterns. It does{" "}
          <span className="font-semibold text-[#0B1B3B]">not</span> guarantee that a link or
          message is legitimate.
        </p>
        <ul className="space-y-1 text-[11px] text-[#475569]">
          <li>
            • <strong className="text-[#0B1B3B]">Checked:</strong> Offline URL structure, brand
            impersonation, scam phrasing, ML classifiers, and configured threat feeds.
          </li>
          <li>
            • <strong className="text-[#0B1B3B]">Not verified:</strong> Live webpage content,
            private bank systems, or newly created domains without prior reports.
          </li>
        </ul>
      </div>
    </section>
  );
}
