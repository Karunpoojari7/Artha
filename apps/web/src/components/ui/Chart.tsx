"use client";

import React from "react";

export function HorizontalDistributionChart({
  items,
  emptyLabel = "No distribution data available.",
}: {
  items: { label: string; value: number; colorClass: string }[];
  emptyLabel?: string;
}) {
  const total = items.reduce((acc, item) => acc + item.value, 0);
  if (total === 0) {
    return (
      <p className="text-xs text-[var(--artha-text-muted)]">{emptyLabel}</p>
    );
  }

  return (
    <div className="space-y-2.5">
      {items.map((item) => {
        const pct = Math.round((item.value / total) * 100);
        return (
          <div key={item.label} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-[var(--artha-navy)]">{item.label}</span>
              <span className="tabular-nums text-[var(--artha-text-muted)]">
                {item.value} ({pct}%)
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--artha-bg-primary)]">
              <div
                className={`h-full rounded-full transition-all ${item.colorClass}`}
                style={{ width: `${Math.max(pct, item.value > 0 ? 3 : 0)}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function ActivitySparkBars({
  points,
}: {
  points: { label: string; count: number }[];
}) {
  if (points.length === 0) {
    return (
      <p className="text-xs text-[var(--artha-text-muted)]">
        No activity trend data recorded for the selected window.
      </p>
    );
  }

  const maxCount = Math.max(...points.map((p) => p.count), 1);
  return (
    <div className="flex h-32 items-end gap-2 pt-3">
      {points.slice(-12).map((pt) => {
        const heightPct = Math.max(
          Math.round((pt.count / maxCount) * 100),
          pt.count > 0 ? 8 : 3
        );
        return (
          <div
            key={pt.label}
            className="flex flex-1 flex-col items-center gap-1"
            title={`${pt.label}: ${pt.count}`}
          >
            <span className="text-[10px] font-medium tabular-nums text-[var(--artha-slate-blue)]">
              {pt.count}
            </span>
            <div className="flex h-20 w-full items-end rounded-sm bg-[var(--artha-bg-primary)] p-0.5">
              <div
                className="w-full rounded-xs bg-[var(--artha-accent)]"
                style={{ height: `${heightPct}%` }}
              />
            </div>
            <span className="max-w-full truncate text-[10px] text-[var(--artha-text-muted)]">
              {pt.label.slice(-5)}
            </span>
          </div>
        );
      })}
    </div>
  );
}
