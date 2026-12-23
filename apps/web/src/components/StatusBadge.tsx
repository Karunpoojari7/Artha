"use client";

import React from "react";

const VARIANT_STYLES: Record<string, string> = {
  CRITICAL: "bg-red-50 text-red-800 border-red-200",
  HIGH: "bg-orange-50 text-orange-800 border-orange-200",
  MEDIUM: "bg-amber-50 text-amber-800 border-amber-200",
  LOW: "bg-sky-50 text-sky-800 border-sky-200",
  INFORMATIONAL: "bg-slate-100 text-slate-700 border-slate-200",
  NEW: "bg-blue-50 text-blue-800 border-blue-200",
  OPEN: "bg-blue-50 text-blue-800 border-blue-200",
  ACKNOWLEDGED: "bg-indigo-50 text-indigo-800 border-indigo-200",
  ASSIGNED: "bg-indigo-50 text-indigo-800 border-indigo-200",
  IN_REVIEW: "bg-amber-50 text-amber-800 border-amber-200",
  IN_PROGRESS: "bg-amber-50 text-amber-800 border-amber-200",
  PENDING_REVIEW: "bg-purple-50 text-purple-800 border-purple-200",
  ESCALATED: "bg-red-50 text-red-800 border-red-200",
  RESOLVED: "bg-emerald-50 text-emerald-800 border-emerald-200",
  CLOSED: "bg-slate-100 text-slate-700 border-slate-200",
  DISMISSED: "bg-slate-100 text-slate-600 border-slate-200",
  REOPENED: "bg-orange-50 text-orange-800 border-orange-200",
  ACTIVE: "bg-emerald-50 text-emerald-800 border-emerald-200",
  REVOKED: "bg-red-50 text-red-800 border-red-200",
  DISCONNECTED: "bg-slate-100 text-slate-600 border-slate-200",
  EXPIRED: "bg-amber-50 text-amber-800 border-amber-200",
  DEBIT: "bg-rose-50 text-rose-800 border-rose-200",
  CREDIT: "bg-emerald-50 text-emerald-800 border-emerald-200",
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
    VARIANT_STYLES[key] ?? "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium tracking-wide ${style}`}
    >
      {label ?? value}
    </span>
  );
}
