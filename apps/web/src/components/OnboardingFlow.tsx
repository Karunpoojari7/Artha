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
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#E8F6FF] px-4 py-8">
      <div className="w-full max-w-lg rounded-3xl border border-[#D9E8F5] bg-white p-8 shadow-lg">
        <div className="flex items-center justify-between">
          <ArthaLogo variant="horizontal" size="sm" />
          <button
            type="button"
            onClick={onFinish}
            className="rounded-md px-2.5 py-1 text-xs font-medium text-[#63748B] hover:bg-[#E8F6FF] hover:text-[#0B3D91]"
          >
            Skip
          </button>
        </div>

        {/* Ocean Breeze Illustration Card */}
        <div
          className="mt-7 flex flex-col items-center justify-center rounded-2xl border border-[#D9E8F5] px-6 py-10 text-center"
          style={{
            background:
              "linear-gradient(160deg, #E8F6FF 0%, #FFFFFF 55%, #E6FCF7 100%)",
          }}
        >
          <div className="flex h-20 w-20 items-center justify-center rounded-2xl bg-gradient-to-br from-[#0B3D91] via-[#3BA7F2] to-[#7FE7D6] text-white shadow-md">
            <Icon className="h-10 w-10" />
          </div>
          <span className="mt-4 inline-flex items-center rounded-full bg-[#7FE7D6]/30 px-3 py-0.5 text-[11px] font-semibold text-[#0B3D91]">
            {slide.badge}
          </span>
        </div>

        <div className="mt-6 text-center">
          <h2 className="font-display text-2xl font-bold text-[#102344]">
            {slide.title}
          </h2>
          <p className="mt-2.5 text-sm leading-relaxed text-[#63748B]">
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
              onClick={() => setIndex(i)}
              aria-label={`Slide ${i + 1}`}
              className={`h-2 rounded-full transition-all ${
                i === index ? "w-7 bg-[#0B3D91]" : "w-2 bg-[#D9E8F5]"
              }`}
            />
          ))}
        </div>

        <div className="mt-7 flex items-center justify-between gap-3">
          {index > 0 ? (
            <button
              type="button"
              onClick={() => setIndex((v) => Math.max(0, v - 1))}
              className="rounded-xl border border-[#D9E8F5] px-4 py-2.5 text-sm font-medium text-[#102344] hover:bg-[#E8F6FF]"
            >
              Back
            </button>
          ) : (
            <span />
          )}

          {isLast ? (
            <button
              type="button"
              onClick={onFinish}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-[#0B3D91] px-5 py-3 text-sm font-semibold text-white shadow-sm hover:bg-[#093277]"
            >
              <span>Get Started</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setIndex((v) => Math.min(SLIDES.length - 1, v + 1))}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-[#0B3D91] px-5 py-3 text-sm font-semibold text-white shadow-sm hover:bg-[#093277]"
            >
              <span>Next</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
