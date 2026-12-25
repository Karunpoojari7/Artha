"use client";

import React, { useEffect } from "react";
import { X } from "lucide-react";

export function ModalDialog({
  open,
  title,
  subtitle,
  onClose,
  children,
  footer,
}: {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#102B50]/40 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="w-full max-w-lg rounded-2xl border border-[var(--artha-border)] bg-[var(--artha-surface)] shadow-xl">
        <div className="flex items-start justify-between border-b border-[var(--artha-border)] px-5 py-3.5">
          <div>
            <h3 className="text-sm font-semibold text-[var(--artha-navy)]">{title}</h3>
            {subtitle ? (
              <p className="mt-0.5 text-xs text-[var(--artha-text-muted)]">{subtitle}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="rounded-lg p-1 text-[var(--artha-text-muted)] hover:bg-[var(--artha-bg-primary)] hover:text-[var(--artha-navy)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="p-5">{children}</div>
        {footer ? (
          <div className="flex justify-end gap-2 rounded-b-2xl border-t border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] px-5 py-3">
            {footer}
          </div>
        ) : null}
      </div>
    </div>
  );
}
