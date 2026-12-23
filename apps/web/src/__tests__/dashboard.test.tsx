import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import DashboardPage from "@/app/page";
import { jsonResponse } from "./mockFetch";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/",
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    accessToken: "token-abc",
    isAuthenticated: true,
    isLoading: false,
    user: {
      id: "u-analyst",
      email: "analyst@artha.in",
      display_name: "Lead Analyst",
      role: "analyst",
      status: "active",
    },
    logout: vi.fn(),
  }),
}));

describe("Overview Dashboard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders real backend metrics and cases without fake numbers", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.includes("/alerts/dashboard/metrics")) {
        return Promise.resolve(
          jsonResponse({
            total_alerts: 12,
            open_alerts: 5,
            by_severity: { CRITICAL: 2, HIGH: 3, MEDIUM: 7 },
            total_exposure_minor: 250000,
          })
        );
      }
      if (url.includes("/cases")) {
        return Promise.resolve(
          jsonResponse({
            items: [
              {
                id: "case-1",
                case_number: "CASE-001",
                title: "Mule Cluster Investigation",
                status: "IN_PROGRESS",
                severity: "CRITICAL",
                priority_level: "CRITICAL",
                created_at: "2026-01-15T10:00:00Z",
              },
            ],
          })
        );
      }
      return Promise.resolve(jsonResponse({ items: [] }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<DashboardPage />);

    expect(await screen.findByText("12")).toBeInTheDocument();
    expect(screen.getAllByText("5").length).toBeGreaterThanOrEqual(1);
    expect(
      screen.getByText(/Mule Cluster Investigation/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Advisory heuristic indicators only/i)
    ).toBeInTheDocument();
  });

  it("shows explicit unavailable error state when metrics endpoint fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse({ detail: "Metrics service unavailable" }, 503)
      )
    );

    render(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Metrics service unavailable"
      );
    });
  });
});
