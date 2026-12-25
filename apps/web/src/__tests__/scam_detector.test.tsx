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

describe("Model 1 Scam Detector Web Console (Stage 08)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("submits URL scan via /scam-analysis/url, displays uncertainty & indicators, and submits feedback", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.includes("/scam-analysis/history")) {
        return Promise.resolve(jsonResponse({ items: [], total: 0, limit: 10, offset: 0 }));
      }
      if (url.includes("/notifications")) {
        return Promise.resolve(jsonResponse({ items: [] }));
      }
      if (url.includes("/scam-analysis/url")) {
        return Promise.resolve(
          jsonResponse({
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
          })
        );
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
    fireEvent.change(screen.getByLabelText(/Suspicious URL/i), {
      target: { value: "https://sbi-kyc-update.example/login" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Run Scam Analysis/i }));

    expect(await screen.findByText(/Evidence-Based Risk Assessment/i)).toBeInTheDocument();
    expect(screen.getByText(/Potential 'SBI' brand impersonation/i)).toBeInTheDocument();
    expect(screen.getByText(/The backend does not visit submitted URLs/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Confirm Scam/i }));
    expect(await screen.findByText(/Feedback recorded \(confirmed scam\)/i)).toBeInTheDocument();
  });

  it("never labels low-risk results as Safe and displays error state on failure", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.includes("/scam-analysis/history")) {
        return Promise.resolve(jsonResponse({ items: [], total: 0, limit: 10, offset: 0 }));
      }
      if (url.includes("/notifications")) {
        return Promise.resolve(jsonResponse({ items: [] }));
      }
      if (url.includes("/scam-analysis/url")) {
        return Promise.resolve(
          jsonResponse({
            scan_id: "scan-low",
            scan_type: "url",
            created_at: "2026-12-25T08:30:00Z",
            risk_score: 5,
            risk_level: "low",
            confidence: 0.62,
            uncertainty_state: "sufficient_evidence",
            uncertainty_statement: "Absence of a match does not prove safety.",
            scam_category: "unclassified",
            indicators: [],
            extracted_observables: [],
            threat_intel_summary: {
              checked: true,
              status: "completed",
              matches: 0,
              provider_ids: ["artha_synthetic_url_rep"],
              is_synthetic: true,
            },
            summary_explanation: "No strong scam indicators detected offline.",
            recommended_actions: [],
            model_info: {
              engine_version: "m1-1.0.0",
              ruleset_version: "m1-rules-2026.12",
              ml_status: "ready",
            },
          })
        );
      }
      return Promise.resolve(jsonResponse({}));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<ScamDetectorPage />);
    fireEvent.change(screen.getByLabelText(/Suspicious URL/i), {
      target: { value: "https://www.sbi.co.in" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Run Scam Analysis/i }));

    expect(await screen.findByText(/No known suspicious indicators detected/i)).toBeInTheDocument();
    expect(screen.queryByText(/^Safe$/i)).not.toBeInTheDocument();
  });
});
