"use client";

import React from "react";

export interface TabItem {
  id: string;
  label: string;
  icon?: React.ReactNode;
}

export function Tabs({
  items,
  activeId,
  onChange,
  variant = "segmented",
  className = "",
}: {
  items: TabItem[];
  activeId: string;
  onChange: (id: string) => void;
  variant?: "segmented" | "underline";
  className?: string;
}) {
  if (variant === "underline") {
    return (
      <div
        role="tablist"
        className={`flex flex-wrap gap-1 border-b border-[var(--artha-border)] ${className}`}
      >
        {items.map((item) => {
          const active = item.id === activeId;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onChange(item.id)}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3 py-2 text-xs font-semibold transition-colors ${
                active
                  ? "border-[var(--artha-accent)] text-[var(--artha-accent)]"
                  : "border-transparent text-[var(--artha-text-muted)] hover:text-[var(--artha-navy)]"
              }`}
            >
              {item.icon}
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>
    );
  }

  return (
    <div
      role="tablist"
      className={`grid rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] p-1 ${className}`}
      style={{ gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }}
    >
      {items.map((item) => {
        const active = item.id === activeId;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(item.id)}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-all ${
              active
                ? "bg-[var(--artha-surface-slate)] text-[var(--artha-accent)] shadow-xs"
                : "text-[var(--artha-slate-blue)] hover:text-[var(--artha-navy)]"
            }`}
          >
            {item.icon}
            <span>{item.label}</span>
          </button>
        );
      })}
    </div>
  );
}
