"use client";

import React, { useState } from "react";
import { ArrowRight, BellRing, LineChart, ShieldCheck } from "lucide-react";
import { ArthaLogo } from "@/components/ArthaLogo";

const SLIDES = [
  {
    id: "threats",
    title: "Stay Ahead of Financial Threats.",
    body: "AI-powered financial monitoring helps you spot suspicious patterns, protect accounts, and safeguard your digital transactions.",
    badge: "Continuous Monitoring",
    icon: ShieldCheck,
  },
  {
    id: "track",
    title: "Track. Detect. Protect.",
    body: "Monitor bank accounts, UPI transfers, and emerging counterparty risks in one unified, privacy-first intelligence workspace.",
    badge: "Explainable Risk Signals",
    icon: LineChart,
  },
  {
    id: "alerts",
    title: "Instant Alerts & Action.",
    body: "Receive real-time alerts for unusual activity with guided verification and structured reporting when something looks off.",
    badge: "Guided Protection",
    icon: BellRing,
  },
];

export function OnboardingFlow({ onFinish }: { onFinish: () => void }) {
  const [index, setIndex] = useState(0);
  const slide = SLIDES[index];
  const Icon = slide.icon;
  const isLast = index === SLIDES.length - 1;

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[var(--artha-bg-primary)] px-4 py-8">
      <div className="w-full max-w-lg rounded-3xl border border-[var(--artha-border)] bg-[var(--artha-surface)] p-8 shadow-lg">
        <div className="flex items-center justify-between">
          <ArthaLogo variant="horizontal" size="sm" />
          <button
            type="button"
            onClick={onFinish}
            className="rounded-md px-2.5 py-1 text-xs font-medium text-[var(--artha-text-muted)] hover:bg-[var(--artha-bg-primary)] hover:text-[var(--artha-accent)]"
          >
            Skip
          </button>
        </div>

        {/* Light Intelligence Blue Illustration Card */}
        <div
          className="mt-7 flex flex-col items-center justify-center rounded-2xl border border-[var(--artha-border)] px-6 py-10 text-center"
          style={{
            background:
              "linear-gradient(160deg, #EAF3FF 0%, #FFFFFF 55%, #F4F8FF 100%)",
          }}
        >
          <div className="flex h-20 w-20 items-center justify-center rounded-2xl bg-[var(--artha-accent)] text-white shadow-md">
            <Icon className="h-10 w-10" />
          </div>
          <span className="mt-4 inline-flex items-center rounded-full border border-[var(--artha-border)] bg-[var(--artha-bg-primary)] px-3 py-0.5 text-[11px] font-semibold text-[var(--artha-accent)]">
            {slide.badge}
          </span>
        </div>

        <div className="mt-6 text-center">
          <h2 className="font-display text-2xl font-bold text-[var(--artha-navy)]">
            {slide.title}
          </h2>
          <p className="mt-2.5 text-sm leading-relaxed text-[var(--artha-text-muted)]">
            {slide.body}
          </p>
        </div>

        {/* Page Indicator */}
        <div
          className="mt-6 flex items-center justify-center gap-2"
          aria-label="Onboarding progress"
        >
          {SLIDES.map((s, i) => (
            <button
              key={s.id}
              type="button"
              aria-label={`Slide ${i + 1}`}
              onClick={() => setIndex(i)}
              className={`h-2 rounded-full transition-all ${
                i === index
                  ? "w-7 bg-[var(--artha-accent)]"
                  : "w-2 bg-[var(--artha-surface-slate)]"
              }`}
            />
          ))}
        </div>

        <button
          type="button"
          onClick={() => (isLast ? onFinish() : setIndex((i) => i + 1))}
          className="mt-7 flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--artha-accent)] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[var(--artha-accent-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/40"
        >
          <span>{isLast ? "Get Started" : "Next"}</span>
          <ArrowRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
