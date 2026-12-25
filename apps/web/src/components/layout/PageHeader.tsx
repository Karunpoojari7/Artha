"use client";

import React from "react";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-surface)] px-4 py-3 shadow-xs">
      <div>
        <h2 className="text-base font-semibold text-[var(--artha-navy)]">{title}</h2>
        {description ? (
          <p className="mt-0.5 text-xs text-[var(--artha-text-muted)]">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}
