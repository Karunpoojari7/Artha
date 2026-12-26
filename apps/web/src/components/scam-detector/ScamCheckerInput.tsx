"use client";

import React from "react";
import { Link2, Mail, MessageSquareWarning, Search } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import type { CheckerTab } from "./types";

interface ExampleShortcut {
  id: string;
  label: string;
  tab: CheckerTab;
  value: string;
}

const EXAMPLE_SHORTCUTS: ExampleShortcut[] = [
  {
    id: "kyc",
    label: "KYC update",
    tab: "message",
    value:
      "Your bank account will be blocked today. Complete KYC immediately using this link: https://bank-verify.co/kyc",
  },
  {
    id: "upi",
    label: "UPI payment request",
    tab: "message",
    value:
      "Congratulations! Accept this UPI collect request of Rs 4,999 and enter your UPI PIN to receive your cashback reward.",
  },
  {
    id: "delivery",
    label: "Delivery scam",
    tab: "url",
    value: "https://indiapost-track-parcel.verify-now.top/confirm?id=8842",
  },
  {
    id: "investment",
    label: "Investment offer",
    tab: "email",
    value:
      "Guaranteed 45% weekly returns in our VIP trading group! Transfer Rs 25,000 today to activate your institutional account.",
  },
];

interface ScamCheckerInputProps {
  activeTab: CheckerTab;
  onTabChange: (tab: CheckerTab) => void;
  urlInput: string;
  onUrlChange: (val: string) => void;
  messageInput: string;
  onMessageChange: (val: string) => void;
  emailInput: string;
  onEmailChange: (val: string) => void;
  submitting: boolean;
  error: string | null;
  onSubmit: (e: React.FormEvent) => void;
}

export function ScamCheckerInput({
  activeTab,
  onTabChange,
  urlInput,
  onUrlChange,
  messageInput,
  onMessageChange,
  emailInput,
  onEmailChange,
  submitting,
  error,
  onSubmit,
}: ScamCheckerInputProps) {
  const currentValue =
    activeTab === "url" ? urlInput : activeTab === "message" ? messageInput : emailInput;
  const maxLength = activeTab === "url" ? 2048 : 5000;
  const trimmedLen = currentValue.trim().length;
  const minRequired = activeTab === "url" ? 4 : 3;
  const canSubmit = !submitting && trimmedLen >= minRequired && currentValue.length <= maxLength;

  const setCurrentValue = (val: string) => {
    if (activeTab === "url") onUrlChange(val);
    else if (activeTab === "message") onMessageChange(val);
    else onEmailChange(val);
  };

  const tabs: { id: CheckerTab; label: string; icon: React.ReactNode }[] = [
    { id: "url", label: "Website URL", icon: <Link2 className="h-4 w-4" /> },
    { id: "message", label: "Message / SMS", icon: <MessageSquareWarning className="h-4 w-4" /> },
    { id: "email", label: "Email Content", icon: <Mail className="h-4 w-4" /> },
  ];

  const placeholder =
    activeTab === "url"
      ? "Paste a suspicious link, e.g. https://bank-verify.co/kyc"
      : activeTab === "message"
        ? "Paste suspicious SMS or WhatsApp text here..."
        : "Paste suspicious email subject and body content here...";

  return (
    <section
      aria-label="Scam Checker Input"
      className="rounded-2xl border border-[#DBEAFE] bg-white p-4 shadow-sm sm:p-5"
    >
      {/* 3-tab segmented switcher */}
      <div
        role="tablist"
        aria-label="Content type"
        className="grid grid-cols-3 gap-1.5 rounded-xl border border-[#DBEAFE] bg-[#F4F8FF] p-1"
      >
        {tabs.map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => onTabChange(tab.id)}
              className={`flex flex-col items-center justify-center gap-1 rounded-lg px-1.5 py-2 text-[11px] font-semibold transition-all sm:flex-row sm:gap-2 sm:px-3 sm:text-sm ${
                isActive
                  ? "bg-gradient-to-r from-[#0A58CA] to-[#1565D8] text-white shadow-sm"
                  : "text-[#334155] hover:bg-white/80 hover:text-[#0B1B3B]"
              }`}
            >
              {tab.icon}
              <span className="truncate">{tab.label}</span>
            </button>
          );
        })}
      </div>

      <form onSubmit={onSubmit} className="mt-3.5 space-y-3">
        <div className="relative rounded-xl border border-[#CBD5E1] bg-[#F8FBFF] focus-within:border-[#0A58CA] focus-within:bg-white focus-within:ring-2 focus-within:ring-[#0A58CA]/15">
          <label htmlFor="scam-checker-textarea" className="sr-only">
            {activeTab === "url"
              ? "Website URL to analyse"
              : activeTab === "message"
                ? "Message or SMS text to analyse"
                : "Email content to analyse"}
          </label>
          <textarea
            id="scam-checker-textarea"
            rows={3}
            maxLength={maxLength}
            value={currentValue}
            onChange={(e) => setCurrentValue(e.target.value)}
            placeholder={placeholder}
            className="block w-full resize-y rounded-xl bg-transparent px-3.5 pt-3 pb-7 text-sm text-[#0B1B3B] placeholder:text-[#64748B] focus:outline-none"
          />
          <span
            aria-live="polite"
            className="pointer-events-none absolute right-3 bottom-2 text-[11px] font-medium text-[#64748B] tabular-nums"
          >
            {currentValue.length} / {maxLength}
          </span>
        </div>

        {error ? (
          <Alert variant="critical" title="Analysis Error">
            {error}
          </Alert>
        ) : null}

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1">
            <span className="text-[11px] font-medium text-[#64748B]">
              Try examples:
            </span>
            {EXAMPLE_SHORTCUTS.map((ex) => (
              <button
                key={ex.id}
                type="button"
                onClick={() => {
                  onTabChange(ex.tab);
                  if (ex.tab === "url") onUrlChange(ex.value);
                  else if (ex.tab === "message") onMessageChange(ex.value);
                  else onEmailChange(ex.value);
                }}
                className="rounded-lg border border-[#DBEAFE] bg-[#EEF5FF] px-2 py-0.5 text-[11px] font-medium text-[#0A58CA] transition-colors hover:bg-[#DBEAFE] focus:outline-none focus:ring-2 focus:ring-[#0A58CA]/30"
              >
                {ex.label}
              </button>
            ))}
          </div>

          <Button
            type="submit"
            loading={submitting}
            disabled={!canSubmit}
            className="min-w-[116px] bg-gradient-to-r from-[#0A58CA] to-[#1565D8] text-white shadow-sm hover:from-[#084298] hover:to-[#0A58CA]"
          >
            <Search className="h-4 w-4" />
            {submitting ? "Analysing..." : "Analyse"}
          </Button>
        </div>
      </form>
    </section>
  );
}
