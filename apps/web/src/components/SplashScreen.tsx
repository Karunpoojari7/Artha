"use client";

import React, { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { ArthaLogo } from "@/components/ArthaLogo";

export function SplashScreen({ onComplete }: { onComplete: () => void }) {
  const [phase, setPhase] = useState<1 | 2 | 3>(1);

  useEffect(() => {
    const t1 = window.setTimeout(() => setPhase(2), 550);
    const t2 = window.setTimeout(() => setPhase(3), 1200);
    const t3 = window.setTimeout(() => onComplete(), 2800);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      window.clearTimeout(t3);
    };
  }, [onComplete]);

  return (
    <div
      className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden px-6 text-[var(--artha-navy)]"
      style={{
        background:
          "linear-gradient(155deg, #EAF3FF 0%, #F4F8FF 52%, #DCE9F8 100%)",
      }}
    >
      {/* Subtle Light Intelligence Blue Wave Layers */}
      <svg
        aria-hidden="true"
        viewBox="0 0 1440 500"
        className="animate-ob-wave pointer-events-none absolute bottom-0 left-0 w-full opacity-55"
        preserveAspectRatio="none"
      >
        <path
          fill="#DCE9F8"
          d="M0,256L80,245.3C160,235,320,213,480,224C640,235,800,277,960,272C1120,267,1280,213,1360,186.7L1440,160L1440,500L0,500Z"
        />
        <path
          fill="#FFFFFF"
          fillOpacity="0.65"
          d="M0,340L120,315C240,290,480,240,720,255C960,270,1200,350,1320,385L1440,420L1440,500L0,500Z"
        />
      </svg>

      {/* Bright Central Visual Focus */}
      <div className="relative z-10 flex max-w-lg flex-col items-center text-center">
        <div
          className={`transition-all duration-700 ${
            phase >= 2 ? "animate-ob-reveal scale-100 opacity-100" : "scale-90 opacity-0"
          }`}
        >
          <div className="rounded-3xl border border-[var(--artha-border)] bg-white p-6 shadow-xl">
            <ArthaLogo variant="mark" size="lg" theme="light" />
          </div>
        </div>

        <div
          className={`mt-6 transition-all duration-700 ${
            phase >= 3 ? "translate-y-0 opacity-100" : "translate-y-3 opacity-0"
          }`}
        >
          <h1 className="font-display text-4xl font-extrabold tracking-[0.18em] text-[var(--artha-navy)] sm:text-5xl">
            ARTHA
          </h1>
          <p className="mt-2 text-lg font-medium text-[var(--artha-slate-blue)]">
            Your Money. Your Intelligence.
          </p>
          <p className="mt-1 text-xs font-semibold uppercase tracking-[0.22em] text-[var(--artha-accent)]">
            Financial Crime Intelligence Platform
          </p>
        </div>

        <button
          type="button"
          onClick={onComplete}
          className="mt-10 inline-flex items-center gap-2 rounded-full bg-[var(--artha-accent)] px-6 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-[var(--artha-accent-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/40"
        >
          <span>Continue</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
