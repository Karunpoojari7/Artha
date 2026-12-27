"use client";

import React from "react";

const VARIANT_STYLES: Record<string, string> = {
  CRITICAL: "bg-[#FDF0F1] text-[#A52931] border-[#F3C1C4]",
  HIGH: "bg-[#FEF3EC] text-[#B44B1A] border-[#F7D1BA]",
  MEDIUM: "bg-[#FEF7EB] text-[#9B6615] border-[#F5D7A1]",
  LOW: "bg-[#EEF5FC] text-[#1D5EA8] border-[#C1DAF5]",
  INFORMATIONAL: "bg-[#F4F8FF] text-[#4773A8] border-[#D5E3F4]",
  NEW: "bg-[#EAF3FF] text-[#0757D5] border-[#C1DAF5]",
  OPEN: "bg-[#EAF3FF] text-[#0757D5] border-[#C1DAF5]",
  ACKNOWLEDGED: "bg-[#DCE9F8] text-[#102B50] border-[#B9D0EC]",
  ASSIGNED: "bg-[#DCE9F8] text-[#102B50] border-[#B9D0EC]",
  IN_REVIEW: "bg-[#FEF7EB] text-[#9B6615] border-[#F5D7A1]",
  IN_PROGRESS: "bg-[#FEF7EB] text-[#9B6615] border-[#F5D7A1]",
  PENDING_REVIEW: "bg-[#EEF5FC] text-[#3985D9] border-[#C1DAF5]",
  ESCALATED: "bg-[#FDF0F1] text-[#A52931] border-[#F3C1C4]",
  RESOLVED: "bg-[#E8F8F5] text-[#0E6F5C] border-[#A3E4D7]",
  CLOSED: "bg-[#F4F8FF] text-[#4773A8] border-[#D5E3F4]",
  DISMISSED: "bg-[#F4F8FF] text-[#64748B] border-[#D5E3F4]",
  REOPENED: "bg-[#FEF3EC] text-[#B44B1A] border-[#F7D1BA]",
  ACTIVE: "bg-[#E8F8F5] text-[#0E6F5C] border-[#A3E4D7]",
  REVOKED: "bg-[#FDF0F1] text-[#A52931] border-[#F3C1C4]",
  DISCONNECTED: "bg-[#F4F8FF] text-[#64748B] border-[#D5E3F4]",
  EXPIRED: "bg-[#FEF7EB] text-[#9B6615] border-[#F5D7A1]",
  DEBIT: "bg-[#FDF0F1] text-[#A52931] border-[#F3C1C4]",
  CREDIT: "bg-[#E8F8F5] text-[#0E6F5C] border-[#A3E4D7]",
  NORMAL: "bg-[#E8F8F5] text-[#0E6F5C] border-[#A3E4D7]",
  ANOMALOUS: "bg-[#FEF7EB] text-[#9B6615] border-[#F5D7A1]",
  HIGHLY_ANOMALOUS: "bg-[#FDF0F1] text-[#A52931] border-[#F3C1C4]",
  INSUFFICIENT_DATA: "bg-[#E8F6FF] text-[#0B3D91] border-[#3BA7F2]",
  ANALYSIS_UNAVAILABLE: "bg-[#F4F8FF] text-[#64748B] border-[#D5E3F4]",
  READY: "bg-[#E8F8F5] text-[#0E6F5C] border-[#A3E4D7]",
  BUILDING: "bg-[#E8F6FF] text-[#0B3D91] border-[#3BA7F2]",
  STALE: "bg-[#FEF7EB] text-[#9B6615] border-[#F5D7A1]",
};

export function StatusBadge({
  value,
  label,
}: {
  value: string;
  label?: string;
}) {
  const key = (value || "").toUpperCase();
  const style =
    VARIANT_STYLES[key] ?? "bg-[#F4F8FF] text-[#4773A8] border-[#D5E3F4]";
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium tracking-wide ${style}`}
    >
      {label ?? value}
    </span>
  );
}
