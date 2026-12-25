"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";

export function useCaseQueryContext(): { caseId: string | null; tab: string | null } {
  const [ctx, setCtx] = useState<{ caseId: string | null; tab: string | null }>({
    caseId: null,
    tab: null,
  });

  useEffect(() => {
    if (typeof window === "undefined") return;
    queueMicrotask(() => {
      const params = new URLSearchParams(window.location.search);
      setCtx({
        caseId: params.get("caseId"),
        tab: params.get("tab"),
      });
    });
  }, []);

  return ctx;
}

const STEPS = [
  { key: "alert", label: "ALERT", href: (cid: string | null) => (cid ? `/alerts?caseId=${cid}` : "/alerts") },
  { key: "case", label: "CASE", href: (cid: string | null) => (cid ? `/cases?caseId=${cid}` : "/cases") },
  { key: "transactions", label: "TRANSACTIONS", href: (cid: string | null) => (cid ? `/transactions?caseId=${cid}` : "/transactions") },
  { key: "trace", label: "TRACE", href: (cid: string | null) => (cid ? `/trace?caseId=${cid}` : "/trace") },
  { key: "intel", label: "INTEL", href: (cid: string | null) => (cid ? `/intel?caseId=${cid}` : "/intel") },
  { key: "evidence", label: "EVIDENCE", href: (cid: string | null) => (cid ? `/cases?caseId=${cid}&tab=evidence` : "/cases") },
  { key: "findings", label: "FINDINGS", href: (cid: string | null) => (cid ? `/cases?caseId=${cid}&tab=findings` : "/cases") },
  { key: "report", label: "REPORT", href: (cid: string | null) => (cid ? `/cases?caseId=${cid}&tab=report` : "/cases") },
];

export function InvestigationContextBar({
  activeStep,
  caseId,
  caseLabel,
}: {
  activeStep: "alert" | "case" | "transactions" | "trace" | "intel" | "evidence" | "findings" | "report";
  caseId?: string | null;
  caseLabel?: string | null;
}) {
  const effectiveCaseId = caseId ?? null;

  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-surface)] px-3.5 py-2.5 text-xs shadow-xs">
      <nav aria-label="Investigation Workflow" className="flex flex-wrap items-center gap-1">
        {STEPS.map((step, idx) => {
          const isActive = step.key === activeStep;
          return (
            <React.Fragment key={step.key}>
              {idx > 0 ? <ChevronRight className="h-3 w-3 text-[var(--artha-border-strong)]" /> : null}
              <Link
                href={step.href(effectiveCaseId)}
                className={`rounded-lg px-2.5 py-1 font-medium tracking-wide transition-colors ${
                  isActive
                    ? "bg-[var(--artha-accent)] text-white"
                    : "text-[var(--artha-slate-blue)] hover:bg-[var(--artha-bg-primary)] hover:text-[var(--artha-navy)]"
                }`}
              >
                {step.label}
              </Link>
            </React.Fragment>
          );
        })}
      </nav>
      {effectiveCaseId ? (
        <span className="rounded-md border border-[var(--artha-info-border)] bg-[var(--artha-bg-primary)] px-2 py-0.5 font-mono text-[11px] text-[var(--artha-accent)]">
          Context: {caseLabel || `${effectiveCaseId.slice(0, 8)}...`}
        </span>
      ) : (
        <span className="text-[11px] text-[var(--artha-text-muted)]">
          Select or open a case to retain case context across modules
        </span>
      )}
    </div>
  );
}
