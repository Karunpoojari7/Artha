"use client";

import React from "react";
import { AlertTriangle, Inbox, Loader2 } from "lucide-react";

export function LoadingState({ message = "Loading records..." }: { message?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-surface)] p-8 text-sm text-[var(--artha-slate-blue)] shadow-xs">
      <Loader2 className="h-4 w-4 animate-spin text-[var(--artha-accent)]" />
      <span>{message}</span>
    </div>
  );
}

export function ErrorState({
  title = "Unable to load data",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col gap-2 rounded-xl border border-[var(--artha-critical-border)] bg-[var(--artha-critical-bg)] p-4 text-sm text-[#9E262E]"
    >
      <div className="flex items-center gap-2 font-medium">
        <AlertTriangle className="h-4 w-4 text-[var(--artha-critical)]" />
        <span>{title}</span>
      </div>
      <p className="text-xs text-[#9E262E]">{message}</p>
      {onRetry ? (
        <div>
          <button
            type="button"
            onClick={onRetry}
            className="mt-1 rounded-lg border border-[var(--artha-critical-border)] bg-white px-2.5 py-1 text-xs font-medium text-[#9E262E] hover:bg-[#FDF0F1]"
          >
            Retry
          </button>
        </div>
      ) : null}
    </div>
  );
}

export function EmptyState({
  title = "No records found",
  description,
}: {
  title?: string;
  description?: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--artha-border-strong)] bg-[var(--artha-surface)] p-8 text-center">
      <Inbox className="h-7 w-7 text-[var(--artha-slate-blue)]" />
      <p className="mt-2 text-sm font-medium text-[var(--artha-navy)]">{title}</p>
      {description ? (
        <p className="mt-1 max-w-md text-xs text-[var(--artha-text-muted)]">
          {description}
        </p>
      ) : null}
    </div>
  );
}
