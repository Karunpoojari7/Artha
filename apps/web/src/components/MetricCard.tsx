"use client";

import React from "react";

export function MetricCard({
  title,
  value,
  subtitle,
  tone = "default",
}: {
  title: string;
  value: string | number;
  subtitle?: string;
  tone?: "default" | "danger" | "warning" | "accent" | "success";
}) {
  const borderAccent =
    tone === "danger"
      ? "border-l-4 border-l-[var(--artha-critical)]"
      : tone === "warning"
        ? "border-l-4 border-l-[var(--artha-warning)]"
        : tone === "success"
          ? "border-l-4 border-l-[var(--artha-success)]"
          : tone === "accent"
            ? "border-l-4 border-l-[var(--artha-accent)]"
            : "";

  return (
    <div
      className={`rounded-xl border border-[var(--artha-border)] bg-[var(--artha-surface)] p-4 shadow-xs ${borderAccent}`}
    >
      <p className="text-xs font-medium uppercase tracking-wider text-[var(--artha-text-muted)]">
        {title}
      </p>
      <p className="mt-1.5 text-2xl font-semibold tabular-nums text-[var(--artha-navy)]">
        {value}
      </p>
      {subtitle ? (
        <p className="mt-1 text-xs text-[var(--artha-slate-blue)]">{subtitle}</p>
      ) : null}
    </div>
  );
}
