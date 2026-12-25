"use client";

import React from "react";

export type BadgeTone = "neutral" | "accent" | "success" | "warning" | "critical" | "info";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral:
    "bg-[var(--artha-surface-slate)]/60 text-[var(--artha-navy)] border-[var(--artha-border)]",
  accent:
    "bg-[var(--artha-bg-primary)] text-[var(--artha-accent)] border-[var(--artha-border)]",
  success:
    "bg-[var(--artha-success-bg)] text-[#0E6F5C] border-[var(--artha-success-border)]",
  warning:
    "bg-[var(--artha-warning-bg)] text-[#9B6615] border-[var(--artha-warning-border)]",
  critical:
    "bg-[var(--artha-critical-bg)] text-[#A52931] border-[var(--artha-critical-border)]",
  info:
    "bg-[var(--artha-info-bg)] text-[#1D5EA8] border-[var(--artha-info-border)]",
};

export function Badge({
  tone = "neutral",
  className = "",
  children,
}: {
  tone?: BadgeTone;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium tracking-wide ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}
