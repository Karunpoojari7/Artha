"use client";

import React from "react";

export function DataTableShell({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`overflow-x-auto rounded-xl border border-[var(--artha-border)] bg-[var(--artha-surface)] shadow-xs ${className}`}
    >
      <table className="min-w-full divide-y divide-[var(--artha-border)] text-left text-sm">
        {children}
      </table>
    </div>
  );
}
