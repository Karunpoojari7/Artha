import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import SentinelPage from "@/app/sentinel/page";
import AlertsPage from "@/app/alerts/page";
import { jsonResponse } from "./mockFetch";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/sentinel",
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    accessToken: "token-customer",
    isAuthenticated: true,
    isLoading: false,
    user: {
      id: "u-cust",
      email: "customer@artha.in",
      role: "customer",
      status: "active",
    },
    logout: vi.fn(),
  }),
}));

describe("Security, XSS Neutralization & RBAC UI Gates", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("hides model training/activation controls for customer role", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ items: [] })));

    render(<SentinelPage />);
    await screen.findByText(/Advisory Score Notice/i);
    expect(
      screen.queryByRole("button", { name: "Train Baseline" })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Activate Model" })
    ).not.toBeInTheDocument();
  });

  it("renders potentially malicious alert titles as escaped text (no XSS execution)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/alerts") && !url.includes("/notifications")) {
          return Promise.resolve(
            jsonResponse({
              items: [
                {
                  id: "a-xss",
                  title: "<script>window.__xss=1</script>Suspicious UPI",
                  severity: "HIGH",
                  status: "NEW",
                  created_at: "2026-01-15T10:00:00Z",
                },
              ],
            })
          );
        }
        return Promise.resolve(jsonResponse({ items: [] }));
      })
    );

    render(<AlertsPage />);
    expect(
      await screen.findByText("<script>window.__xss=1</script>Suspicious UPI")
    ).toBeInTheDocument();
    expect((window as unknown as { __xss?: number }).__xss).toBeUndefined();
  });
});
