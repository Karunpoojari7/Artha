"use client";

import React from "react";
import { History } from "lucide-react";

export function EmptyHistoryState() {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#DBEAFE] bg-[#F4F8FF] px-4 py-6 text-center">
      <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[#EEF5FF] text-[#0A58CA]">
        <History className="h-5 w-5" />
      </div>
      <p className="mt-2.5 text-xs font-semibold text-[#0B1B3B]">No scans recorded yet</p>
      <p className="mt-1 text-[11px] text-[#64748B]">
        Your recent URL, SMS, and email checks will appear here.
      </p>
    </div>
  );
}
