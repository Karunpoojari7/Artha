import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import ScamDetectorPage from "@/app/scam-detector/page";
import { jsonResponse } from "./mockFetch";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/scam-detector",
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: {
      id: "u-1",
      display_name: "Karun H G",
      email: "user@artha.local",
      role: "customer",
      status: "active",
      created_at: "2026-12-25T00:00:00Z",
    },
    accessToken: "token-123",
    isAuthenticated: true,
    isRestoring: false,
    mfaEnrollmentRequired: false,
    logout: vi.fn(),
  }),
}));

const SAMPLE_URL_RESULT = {
  scan_id: "scan-1",
  scan_type: "url",
  created_at: "2026-12-25T08:30:00Z",
  normalized_url: {
    scheme: "https",
    ascii_host: "sbi-kyc-update.example",
    unicode_host: "sbi-kyc-update.example",
    is_idn: false,
    path_redacted: "/login",
    url_fingerprint: "abc",
  },
  risk_score: 88,
  risk_level: "critical",
  confidence: 0.92,
  uncertainty_state: "sufficient_evidence",
  uncertainty_statement: "The backend does not visit submitted URLs.",
  scam_category: "credential_phishing",
  indicators: [
    {
      code: "BRAND_IMPERSONATION_DOMAIN",
      category: "url_lexical",
      severity: "critical",
      title: "Potential 'SBI' brand impersonation in domain",
      evidence: "Host 'sbi-kyc-update.example' references 'sbi' outside official domains.",
      weight: 38,
    },
  ],
  extracted_observables: [],
  threat_intel_summary: {
    checked: true,
    status: "completed",
    matches: 1,
    provider_ids: ["artha_synthetic_url_rep"],
    is_synthetic: true,
  },
  summary_explanation: "High-risk scam indicators detected (CRITICAL, score 88/100).",
  recommended_actions: [
    {
      priority: 1,
      action_code: "DO_NOT_INTERACT",
      label: "Do not click links, install apps, or share OTP/PIN",
      details: "Verify directly inside your official bank app.",
    },
  ],
  model_info: {
    engine_version: "m1-1.0.0",
    ruleset_version: "m1-rules-2026.12",
    url_model_version: "m1-url-tfidf-v1",
    ml_status: "ready",
  },
};

describe("Model 1 Scam Checker Web Console", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("submits URL scan via /scam-analysis/url, displays uncertainty & indicators, and submits feedback", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.includes("/scam-analysis/history")) {
        return Promise.resolve(jsonResponse({ items: [], total: 0, limit: 15, offset: 0 }));
      }
      if (url.includes("/scam-analysis/health")) {
        return Promise.resolve(
          jsonResponse({
            status: "ok",
            engine_version: "m1-1.0.0",
            ruleset_version: "m1-rules-2026.12",
            ml_status: "ready",
            threat_intel_enabled: true,
            retention_days: 30,
          })
        );
      }
      if (url.includes("/notifications")) {
        return Promise.resolve(jsonResponse({ items: [] }));
      }
      if (url.includes("/scam-analysis/url")) {
        return Promise.resolve(jsonResponse(SAMPLE_URL_RESULT));
      }
      if (url.includes("/scam-analysis/feedback")) {
        return Promise.resolve(
          jsonResponse({
            feedback_id: "fb-1",
            scan_id: "scan-1",
            label: "confirmed_scam",
            created_at: "2026-12-25T08:31:00Z",
          })
        );
      }
      return Promise.resolve(jsonResponse({}));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<ScamDetectorPage />);

    // Switch to Website URL tab
    fireEvent.click(screen.getByRole("tab", { name: /Website URL/i }));

    const input = screen.getByLabelText(/Website URL to analyse/i);
    fireEvent.change(input, { target: { value: "https://sbi-kyc-update.example/login" } });

    expect(screen.getByText(/36 \/ 2048/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: /^Analyse$/i }));

    expect(await screen.findByText(/Potential 'SBI' brand impersonation in domain/i)).toBeTruthy();
    expect(screen.getByText(/The backend does not visit submitted URLs/i)).toBeTruthy();
    expect(screen.getByText("88")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: /Confirm Scam/i }));
    expect(await screen.findByText(/Feedback recorded/i)).toBeTruthy();
  });

  it("supports Email Content tab, example shortcuts, and never displays Verified Safe for low risk", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.includes("/scam-analysis/history")) {
        return Promise.resolve(
          jsonResponse({
            items: [
              {
                scan_id: "scan-hist-1",
                scan_type: "url",
                normalized_host: "sbi-kyc-update.example",
                redacted_preview: null,
                risk_score: 88,
                risk_level: "critical",
                confidence: 0.92,
                uncertainty_state: "sufficient_evidence",
                scam_category: "credential_phishing",
                created_at: "2026-12-25T08:30:00Z",
              },
            ],
            total: 1,
            limit: 15,
            offset: 0,
          })
        );
      }
      if (url.includes("/scam-analysis/scans/scan-hist-1")) {
        return Promise.resolve(jsonResponse(SAMPLE_URL_RESULT));
      }
      if (url.includes("/scam-analysis/health")) {
        return Promise.resolve(
          jsonResponse({
            status: "ok",
            engine_version: "m1-1.0.0",
            ruleset_version: "m1-rules-2026.12",
            ml_status: "ready",
            threat_intel_enabled: true,
            retention_days: 30,
          })
        );
      }
      if (url.includes("/notifications")) {
        return Promise.resolve(jsonResponse({ items: [] }));
      }
      if (url.includes("/scam-analysis/message")) {
        return Promise.resolve(
          jsonResponse({
            scan_id: "scan-2",
            scan_type: "message",
            created_at: "2026-12-25T08:35:00Z",
            redacted_preview: "Hello, your invoice is ready.",
            risk_score: 5,
            risk_level: "low",
            confidence: 0.65,
            uncertainty_state: "insufficient_evidence",
            uncertainty_statement: "Absence of indicators does not guarantee safety.",
            scam_category: "none_detected",
            indicators: [],
            extracted_observables: [],
            threat_intel_summary: {
              checked: false,
              status: "not_applicable",
              matches: 0,
              provider_ids: [],
              is_synthetic: true,
            },
            summary_explanation: "No known suspicious indicators detected.",
            recommended_actions: [
              {
                priority: 1,
                action_code: "STAY_CAUTIOUS",
                label: "Verify independently",
                details: "Confirm unexpected requests through official channels.",
              },
            ],
            model_info: {
              engine_version: "m1-1.0.0",
              ruleset_version: "m1-rules-2026.12",
              message_model_version: "m1-msg-tfidf-v1",
              ml_status: "ready",
            },
          })
        );
      }
      return Promise.resolve(jsonResponse({}));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<ScamDetectorPage />);

    // Click an example shortcut (Investment offer switches to Email Content)
    fireEvent.click(screen.getByRole("button", { name: /Investment offer/i }));
    fireEvent.click(screen.getByRole("button", { name: /^Analyse$/i }));

    expect(await screen.findByText(/Inconclusive — Insufficient Evidence/i)).toBeTruthy();
    expect(screen.queryByText(/Verified Safe/i)).toBeNull();

    // Click a recent scan to load full details
    const histItem = await screen.findByText(/sbi-kyc-update\.example/i);
    fireEvent.click(histItem);
    expect(await screen.findByText(/Potential 'SBI' brand impersonation in domain/i)).toBeTruthy();
  });
});
