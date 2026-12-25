"use client";

import React from "react";
import { AlertCircle, CheckCircle2, Info, TriangleAlert } from "lucide-react";

type AlertVariant = "info" | "success" | "warning" | "critical";

const ALERT_STYLES: Record<AlertVariant, { box: string; icon: React.ReactNode }> = {
  info: {
    box: "border-[var(--artha-info-border)] bg-[var(--artha-info-bg)] text-[var(--artha-navy)]",
    icon: <Info className="h-4 w-4 shrink-0 text-[var(--artha-info)]" />,
  },
  success: {
    box: "border-[var(--artha-success-border)] bg-[var(--artha-success-bg)] text-[#0E6F5C]",
    icon: <CheckCircle2 className="h-4 w-4 shrink-0 text-[var(--artha-success)]" />,
  },
  warning: {
    box: "border-[var(--artha-warning-border)] bg-[var(--artha-warning-bg)] text-[#8A5A11]",
    icon: <TriangleAlert className="h-4 w-4 shrink-0 text-[var(--artha-warning)]" />,
  },
  critical: {
    box: "border-[var(--artha-critical-border)] bg-[var(--artha-critical-bg)] text-[#9E262E]",
    icon: <AlertCircle className="h-4 w-4 shrink-0 text-[var(--artha-critical)]" />,
  },
};

export function Alert({
  variant = "info",
  title,
  children,
  className = "",
}: {
  variant?: AlertVariant;
  title?: string;
  children: React.ReactNode;
  className?: string;
}) {
  const s = ALERT_STYLES[variant];
  return (
    <div
      role={variant === "critical" || variant === "warning" ? "alert" : "status"}
      className={`flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-xs ${s.box} ${className}`}
    >
      <div className="mt-0.5">{s.icon}</div>
      <div className="min-w-0 flex-1">
        {title ? <p className="font-semibold">{title}</p> : null}
        <div className={title ? "mt-0.5" : ""}>{children}</div>
      </div>
    </div>
  );
}
