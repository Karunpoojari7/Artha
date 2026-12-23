import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import CasesPage from "@/app/cases/page";
import { jsonResponse } from "./mockFetch";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/cases",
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

describe("Integrated Investigation Workspace", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders workflow bar, case detail tabs, evidence integrity, and report summary", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.endsWith("/cases")) {
        return Promise.resolve(
          jsonResponse([
            {
              id: "case-1",
              case_number: "CASE-101",
              title: "Mule Cluster Investigation",
              severity: "CRITICAL",
              priority_level: "P1",
              status: "IN_PROGRESS",
              created_at: "2026-12-01T10:00:00Z",
            },
          ])
        );
      }
      if (url.endsWith("/cases/case-1")) {
        return Promise.resolve(
          jsonResponse({
            id: "case-1",
            case_number: "CASE-101",
            title: "Mule Cluster Investigation",
            severity: "CRITICAL",
            priority_level: "P1",
            status: "IN_PROGRESS",
            created_at: "2026-12-01T10:00:00Z",
          })
        );
      }
      if (url.endsWith("/cases/case-1/report")) {
        return Promise.resolve(
          jsonResponse({
            case_id: "case-1",
            case_number: "CASE-101",
            title: "Mule Cluster Investigation",
            status: "IN_PROGRESS",
            severity: "CRITICAL",
            custody_chain_complete: true,
            custody_issues: [],
            evidence_summary: [
              {
                evidence_id: "ev-1",
                category: "document",
                title: "Bank Statement PDF",
                source_module: "ARTHA_RESPONSE",
                sha256_hash: "abc123def456",
                integrity_status: "verified",
                custody_event_count: 1,
              },
            ],
            findings: [],
          })
        );
      }
      return Promise.resolve(jsonResponse([]));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<CasesPage />);

    expect(await screen.findByText("ALERT")).toBeInTheDocument();
    const row = await screen.findByText("Mule Cluster Investigation");
    fireEvent.click(row);

    expect(await screen.findByText("Custody Verified")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Evidence & Custody/i }));
    expect(await screen.findByText("Bank Statement PDF")).toBeInTheDocument();
    expect(screen.getByText("verified")).toBeInTheDocument();
  });
});
