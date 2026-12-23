import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { formatPaiseToINR } from "@/lib/format";
import TransactionsPage from "@/app/transactions/page";
import TracePage from "@/app/trace/page";
import SentinelPage from "@/app/sentinel/page";
import { jsonResponse } from "./mockFetch";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/transactions",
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

describe("Transactions, TRACE & SENTINEL Workspaces", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("formats integer paise accurately to INR without float drift", () => {
    expect(formatPaiseToINR(1250050)).toContain("12,500.50");
    expect(formatPaiseToINR(100)).toContain("1.00");
  });

  it("renders normalized transactions in INR", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse({
          items: [
            {
              id: "tx-1",
              connection_id: "conn-1",
              occurred_at: "2026-01-15T10:00:00Z",
              amount_minor: 500000,
              currency: "INR",
              direction: "DEBIT",
              transaction_type: "UPI",
              counterparty_name: "Rohan Traders",
            },
          ],
        })
      )
    );

    render(<TransactionsPage />);
    expect(await screen.findByText("Rohan Traders")).toBeInTheDocument();
    expect(screen.getByText(/5,000\.00/)).toBeInTheDocument();
  });

  it("renders TRACE SVG graph with investigative lead disclaimer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/trace/graph/nodes")) {
          return Promise.resolve(
            jsonResponse({
              items: [
                {
                  id: "n-1",
                  entity_type: "ACCOUNT",
                  display_label: "Primary Account",
                  resolution_status: "CONFIRMED",
                },
                {
                  id: "n-2",
                  entity_type: "COUNTERPARTY",
                  display_label: "Counterparty X",
                  resolution_status: "INFERRED",
                },
              ],
            })
          );
        }
        if (url.includes("/trace/graph/edges")) {
          return Promise.resolve(
            jsonResponse({
              items: [
                {
                  id: "e-1",
                  source_entity_id: "n-1",
                  target_entity_id: "n-2",
                  relationship_type: "TRANSFERRED_TO",
                  total_amount_minor: 250000,
                  is_inferred: false,
                },
              ],
            })
          );
        }
        return Promise.resolve(jsonResponse({ items: [] }));
      })
    );

    render(<TracePage />);
    expect(
      await screen.findByRole("img", {
        name: "ARTHA TRACE Financial Relationship Graph",
      })
    ).toBeInTheDocument();
    expect(
      screen.getByText(/do not constitute proof of criminal activity/i)
    ).toBeInTheDocument();
  });

  it("displays SENTINEL advisory score notice", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ items: [] })));

    render(<SentinelPage />);
    expect(
      await screen.findByText(/not calibrated probabilities of fraud/i)
    ).toBeInTheDocument();
  });
});
