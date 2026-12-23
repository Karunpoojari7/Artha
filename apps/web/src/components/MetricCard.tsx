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
  tone?: "default" | "danger" | "warning" | "accent";
}) {
  const borderAccent =
    tone === "danger"
      ? "border-l-4 border-l-red-600"
      : tone === "warning"
        ? "border-l-4 border-l-amber-500"
        : tone === "accent"
          ? "border-l-4 border-l-blue-700"
          : "";

  return (
    <div
      className={`rounded-lg border border-slate-200 bg-white p-4 shadow-xs ${borderAccent}`}
    >
      <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
        {title}
      </p>
      <p className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
        {value}
      </p>
      {subtitle ? (
        <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
      ) : null}
    </div>
  );
}
