"use client";

import React from "react";
import {
  Activity,
  Crosshair,
  GitFork,
  Landmark,
  Layers,
  Search,
  Shield,
  Zap,
} from "lucide-react";

const FEATURES = [
  {
    icon: Shield,
    title: "MFA & Passkeys",
    description: "Phishing-resistant WebAuthn & TOTP enforcement.",
  },
  {
    icon: Activity,
    title: "Fraud Investigation",
    description: "Real-time fraud scoring and case triage.",
  },
  {
    icon: GitFork,
    title: "Money-Trail Analysis",
    description: "Multi-hop mule & entity graph tracing.",
  },
  {
    icon: Search,
    title: "Threat Intelligence",
    description: "Verified IOC & provider enrichment.",
  },
];

const TRUST_INDICATORS = [
  {
    icon: Layers,
    title: "Enterprise-Grade",
    subtitle: "Security & Audit Trails",
  },
  {
    icon: Zap,
    title: "Real-time",
    subtitle: "Intelligence & Alerts",
  },
  {
    icon: Landmark,
    title: "Financial Crime",
    subtitle: "Investigation Suite",
  },
];

export function FeatureGrid() {
  return (
    <section className="z-10 hidden space-y-6 md:block lg:col-span-7">
      {/* Eyebrow Badge */}
      <div className="inline-flex items-center gap-2 rounded-full border border-[#BFDBFE] bg-white/75 px-3.5 py-1.5 text-xs font-semibold tracking-[0.08em] text-[#0B1B3B] backdrop-blur-sm">
        <Crosshair className="h-3.5 w-3.5 text-[#0A58CA]" />
        <span>FINANCIAL CRIME INTELLIGENCE</span>
      </div>

      {/* Hero Headline & Subtitle */}
      <div className="space-y-3.5">
        <h1 className="font-display text-5xl font-extrabold leading-[1.04] tracking-[-0.03em] text-[#0B1B3B] xl:text-[64px]">
          <span className="whitespace-nowrap">Detect. Trace.</span>
          <br />
          <span className="text-[#0A58CA]">
            Disrupt.
            <span
              aria-hidden="true"
              className="animate-artha-cursor ml-1 inline-block font-normal text-[#0A58CA]"
            >
              |
            </span>
          </span>
        </h1>
        <p className="max-w-[520px] text-base leading-relaxed text-[#334155] lg:text-[17px]">
          A unified intelligence platform to investigate financial fraud, trace
          multi-hop money trails, and proactively prevent financial crime.
        </p>
      </div>

      {/* 2x2 Feature Glass Cards Grid */}
      <div className="grid max-w-[600px] grid-cols-1 gap-4 sm:grid-cols-2">
        {FEATURES.map((feature) => {
          const Icon = feature.icon;
          return (
            <div
              key={feature.title}
              className="flex items-start gap-3.5 rounded-2xl border border-[#C7DDFB] bg-[#EAF2FF]/80 p-4 shadow-[0_8px_24px_rgba(10,88,202,0.06)] backdrop-blur-md transition hover:bg-[#EAF2FF]/95"
            >
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-[#DCEBFF]/85 text-[#0A58CA]">
                <Icon className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <h2 className="text-sm font-semibold text-[#0B1B3B]">
                  {feature.title}
                </h2>
                <p className="mt-0.5 line-clamp-2 text-xs leading-snug text-[#475569]">
                  {feature.description}
                </p>
              </div>
            </div>
          );
        })}
      </div>

      {/* Bottom Trust Bar */}
      <div className="flex flex-wrap items-center gap-x-9 gap-y-3 pt-4 text-[#0B1B3B]">
        {TRUST_INDICATORS.map((item) => {
          const Icon = item.icon;
          return (
            <div key={item.title} className="flex items-center gap-2.5">
              <Icon className="h-4 w-4 shrink-0 text-[#0A58CA]" />
              <div className="text-xs leading-tight">
                <p className="font-bold text-[#0B1B3B]">{item.title}</p>
                <p className="text-[#475569]">{item.subtitle}</p>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
