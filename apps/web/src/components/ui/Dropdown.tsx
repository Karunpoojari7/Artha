"use client";

import React, { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";

export interface DropdownOption {
  id: string;
  label: string;
  onSelect: () => void;
  danger?: boolean;
}

export function Dropdown({
  label,
  options,
  className = "",
}: {
  label: string;
  options: DropdownOption[];
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onOutside = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    window.addEventListener("mousedown", onOutside);
    return () => window.removeEventListener("mousedown", onOutside);
  }, [open]);

  return (
    <div ref={ref} className={`relative inline-block ${className}`}>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--artha-border)] bg-[var(--artha-surface)] px-3 py-1.5 text-xs font-medium text-[var(--artha-navy)] hover:bg-[var(--artha-bg-supporting)] focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/25"
      >
        <span>{label}</span>
        <ChevronDown className="h-3.5 w-3.5 text-[var(--artha-text-muted)]" />
      </button>
      {open ? (
        <div
          role="menu"
          className="absolute right-0 z-30 mt-1.5 w-48 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-surface)] p-1 shadow-lg"
        >
          {options.map((opt) => (
            <button
              key={opt.id}
              type="button"
              role="menuitem"
              onClick={() => {
                setOpen(false);
                opt.onSelect();
              }}
              className={`flex w-full items-center rounded-lg px-2.5 py-1.5 text-left text-xs font-medium transition-colors ${
                opt.danger
                  ? "text-[var(--artha-critical)] hover:bg-[var(--artha-critical-bg)]"
                  : "text-[var(--artha-navy)] hover:bg-[var(--artha-bg-primary)]"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
