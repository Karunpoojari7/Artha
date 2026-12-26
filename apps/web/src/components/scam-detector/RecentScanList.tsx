"use client";

import React from "react";
import { ArrowRight, Link2, MessageSquareWarning } from "lucide-react";
import { formatTimestamp } from "@/lib/format";
import { EmptyHistoryState } from "./EmptyHistoryState";
import { RiskBadge } from "./RiskBadge";
import type { ScamHistoryItem } from "./types";

export function RecentScanList({
  items,
  selectedScanId,
  onSelectScan,
  showAll,
  onToggleShowAll,
}: {
  items: ScamHistoryItem[];
  selectedScanId?: string | null;
  onSelectScan: (scanId: string) => void;
  showAll: boolean;
  onToggleShowAll: () => void;
}) {
  const visible = showAll ? items : items.slice(0, 4);

  return (
    <section
      aria-label="Recent Scans"
      className="rounded-2xl border border-[#DBEAFE] bg-white p-4 shadow-sm"
    >
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold text-[#0B1B3B]">Recent Scans</h3>
        {items.length > 4 ? (
          <button
            type="button"
            onClick={onToggleShowAll}
            className="inline-flex items-center gap-1 text-xs font-semibold text-[#0A58CA] hover:underline"
          >
            <span>{showAll ? "Show Less" : "View All"}</span>
            <ArrowRight className="h-3 w-3" />
          </button>
        ) : null}
      </div>

      <div className="mt-3">
        {items.length === 0 ? (
          <EmptyHistoryState />
        ) : (
          <ul className="space-y-2">
            {visible.map((item) => {
              const isSelected = selectedScanId === item.scan_id;
              const isUrl = item.scan_type === "url";
              return (
                <li key={item.scan_id}>
                  <button
                    type="button"
                    onClick={() => onSelectScan(item.scan_id)}
                    className={`flex w-full items-center justify-between gap-2.5 rounded-xl border p-2.5 text-left transition-colors ${
                      isSelected
                        ? "border-[#0A58CA] bg-[#EEF5FF]"
                        : "border-[#E2E8F0] bg-[#F8FBFF] hover:border-[#BFDBFE] hover:bg-white"
                    }`}
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#EEF5FF] text-[#0A58CA]">
                        {isUrl ? (
                          <Link2 className="h-4 w-4" />
                        ) : (
                          <MessageSquareWarning className="h-4 w-4" />
                        )}
                      </span>
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold text-[#0B1B3B]">
                          {item.normalized_host || item.redacted_preview || item.scan_type.toUpperCase()}
                        </p>
                        <p className="mt-0.5 text-[11px] text-[#64748B]">
                          {formatTimestamp(item.created_at)}
                        </p>
                      </div>
                    </div>

                    <div className="shrink-0">
                      <RiskBadge level={item.risk_level} />
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
