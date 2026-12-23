"use client";

import React from "react";
import { AlertTriangle, Inbox, Loader2 } from "lucide-react";

export function LoadingState({ message = "Loading records..." }: { message?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 rounded-lg border border-slate-200 bg-white p-8 text-sm text-slate-600">
      <Loader2 className="h-4 w-4 animate-spin text-blue-700" />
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
      className="flex flex-col gap-2 rounded-lg border border-red-200 bg-red-50/70 p-4 text-sm text-red-900"
    >
      <div className="flex items-center gap-2 font-medium">
        <AlertTriangle className="h-4 w-4 text-red-700" />
        <span>{title}</span>
      </div>
      <p className="text-xs text-red-800">{message}</p>
      {onRetry ? (
        <div>
          <button
            type="button"
            onClick={onRetry}
            className="mt-1 rounded border border-red-300 bg-white px-2.5 py-1 text-xs font-medium text-red-800 hover:bg-red-100"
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
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
      <Inbox className="h-7 w-7 text-slate-400" />
      <p className="mt-2 text-sm font-medium text-slate-700">{title}</p>
      {description ? (
        <p className="mt-1 max-w-md text-xs text-slate-500">{description}</p>
      ) : null}
    </div>
  );
}
