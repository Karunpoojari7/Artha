import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import IntelPage from "@/app/intel/page";
import { jsonResponse } from "./mockFetch";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/intel",
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    accessToken: "token-customer",
    isAuthenticated: true,
    user: {
      id: "u-cust",
      email: "customer@artha.in",
      role: "customer",
      status: "active",
    },
    logout: vi.fn(),
  }),
}));

describe("ARTHA INTEL Console Page", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders INTEL overview and findings without exposing analyst review controls to customers", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/intel/overview")) {
          return Promise.resolve(
            jsonResponse({
              engine_version: "intel-v1.0",
              scoring_version: "intel-score-v1.0",
              total_findings: 1,
              unreviewed_findings: 1,
              latest_analysis: {
                id: "an-1",
                transactions_analyzed: 12,
                deduplicated_exposure_minor: 4500000,
                created_at: "2026-12-23T10:00:00Z",
              },
            })
          );
        }
        if (url.includes("/intel/findings")) {
          return Promise.resolve(
            jsonResponse({
              items: [
                {
                  id: "f-1",
                  pattern_code: "INTEL-PAT-07",
                  detection_category: "STRUCTURING_INDICATOR",
                  title: "Repeated near-threshold transaction cluster",
                  intel_score: 52,
                  evidential_strength: "MODERATE",
                  review_status: "UNREVIEWED",
                  transaction_refs_json: ["tx-1"],
                  entity_refs_json: ["conn:c1"],
                  deduplicated_exposure_minor: 4500000,
                  window_start: "2026-12-01T00:00:00Z",
                  window_end: "2026-12-23T00:00:00Z",
                  explanation: "Near threshold cluster",
                  limitations_json: ["Limit splitting may be benign"],
                  suggested_actions_json: ["Aggregate daily totals"],
                  detected_at: "2026-12-23T10:00:00Z",
                },
              ],
            })
          );
        }
        if (url.includes("/intel/network")) {
          return Promise.resolve(
            jsonResponse({
              total_entities: 4,
              total_relationships: 3,
              observed_relationships: 2,
              inferred_relationships: 1,
              analytical_hypotheses: [],
            })
          );
        }
        return Promise.resolve(jsonResponse({ items: [] }));
      })
    );

    render(<IntelPage />);
    expect(
      await screen.findByText(/INTEL-PAT-07 · Repeated near-threshold/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/never calibrated fraud probabilities/i)
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Mark Relevant" })
    ).not.toBeInTheDocument();
  });
});
