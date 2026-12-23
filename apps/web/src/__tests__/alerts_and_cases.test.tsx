import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import AlertsPage from "@/app/alerts/page";
import CasesPage from "@/app/cases/page";
import { jsonResponse } from "./mockFetch";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/alerts",
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    accessToken: "token-abc",
    isAuthenticated: true,
    isLoading: false,
    user: {
      id: "u-analyst",
      email: "analyst@artha.in",
      role: "analyst",
      status: "active",
    },
    logout: vi.fn(),
  }),
}));

describe("Alerts & Investigation Cases Workflows", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders alert queue and opens alert detail with lifecycle controls", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.endsWith("/alerts/a-1")) {
        return Promise.resolve(
          jsonResponse({
            id: "a-1",
            title: "High Velocity UPI Burst",
            severity: "CRITICAL",
            status: "NEW",
            created_at: "2026-01-15T10:00:00Z",
            source_references: [
              {
                id: "sr-1",
                source_module: "SENTINEL",
                source_type: "ASSESSMENT",
                source_id: "assm-99",
              },
            ],
          })
        );
      }
      if (url.endsWith("/alerts/a-1/comments")) {
        return Promise.resolve(jsonResponse({ items: [] }));
      }
      if (url.includes("/alerts") && !url.includes("/notifications")) {
        return Promise.resolve(
          jsonResponse({
            items: [
              {
                id: "a-1",
                title: "High Velocity UPI Burst",
                severity: "CRITICAL",
                status: "NEW",
                financial_exposure_minor: 500000,
                created_at: "2026-01-15T10:00:00Z",
              },
            ],
          })
        );
      }
      return Promise.resolve(jsonResponse({ items: [] }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<AlertsPage />);

    const row = await screen.findByText("High Velocity UPI Burst");
    fireEvent.click(row);

    expect(await screen.findByText(/SENTINEL · ASSESSMENT/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Escalate" })).toBeInTheDocument();
  });

  it("renders case workspace and allows creating an investigation case", async () => {
    const fetchMock = vi.fn((url: string, opts?: RequestInit) => {
      if (url.endsWith("/cases") && opts?.method === "POST") {
        return Promise.resolve(
          jsonResponse(
            {
              id: "c-new",
              case_number: "CASE-002",
              title: "Suspicious Pass-Through Case",
              severity: "HIGH",
              priority_level: "HIGH",
              status: "OPEN",
              created_at: "2026-01-15T11:00:00Z",
            },
            201
          )
        );
      }
      if (url.endsWith("/cases/c-new")) {
        return Promise.resolve(
          jsonResponse({
            id: "c-new",
            case_number: "CASE-002",
            title: "Suspicious Pass-Through Case",
            severity: "HIGH",
            priority_level: "HIGH",
            status: "OPEN",
            created_at: "2026-01-15T11:00:00Z",
            evidence_items: [],
            findings: [],
          })
        );
      }
      return Promise.resolve(jsonResponse({ items: [] }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<CasesPage />);

    fireEvent.change(await screen.findByPlaceholderText("Case title..."), {
      target: { value: "Suspicious Pass-Through Case" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create Case" }));

    expect(
      await screen.findByText("Investigation case created.")
    ).toBeInTheDocument();
  });
});
