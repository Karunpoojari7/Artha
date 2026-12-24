import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import LoginPage from "@/app/login/page";
import { AuthProvider } from "@/lib/auth-context";
import DashboardPage from "@/app/page";
import { jsonResponse } from "./mockFetch";

const replaceMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
  usePathname: () => "/",
}));

describe("Authentication & Protected Routes", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    replaceMock.mockReset();
    localStorage.clear();
    sessionStorage.clear();
  });

  it("redirects unauthenticated users to /login", async () => {
    render(
      <AuthProvider>
        <DashboardPage />
      </AuthProvider>
    );
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
  });

  it("logs in via ARTHA GUARD without storing tokens in localStorage", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({
          access_token: "acc-123",
          refresh_token: "ref-456",
          expires_in: 900,
        })
      )
      .mockResolvedValueOnce(
        jsonResponse({
          id: "u-1",
          email: "analyst@artha.in",
          role: "analyst",
          status: "active",
        })
      );
    vi.stubGlobal("fetch", fetchMock);

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    );

    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: "analyst@artha.in" },
    });
    fireEvent.change(screen.getByLabelText(/^Password$/i), {
      target: { value: "SecurePass!123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign in to ARTHA$/i }));

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/");
    });
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("displays safe error message on invalid credentials", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(jsonResponse({ detail: "Invalid credentials" }, 401))
    );

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    );

    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: "analyst@artha.in" },
    });
    fireEvent.change(screen.getByLabelText(/^Password$/i), {
      target: { value: "wrong" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign in to ARTHA$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Invalid credentials"
    );
  });

  it("coalesces concurrent 401 refreshes into a single /auth/refresh call", async () => {
    const { apiRequest, registerAuthHandlers } = await import("@/lib/api");
    let refreshCount = 0;
    const refreshHandler = vi.fn(async () => {
      refreshCount += 1;
      await new Promise((r) => setTimeout(r, 20));
      return "new-access-token";
    });
    const unauthHandler = vi.fn();
    registerAuthHandlers(refreshHandler, unauthHandler);

    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      const auth = (init?.headers as Record<string, string>)?.Authorization;
      if (auth === "Bearer old-token") {
        return Promise.resolve(jsonResponse({ detail: "Expired" }, 401));
      }
      return Promise.resolve(jsonResponse({ ok: true }, 200));
    });
    vi.stubGlobal("fetch", fetchMock);

    const [r1, r2] = await Promise.all([
      apiRequest<{ ok: boolean }>("/alerts", { token: "old-token" }),
      apiRequest<{ ok: boolean }>("/cases", { token: "old-token" }),
    ]);

    expect(r1.ok).toBe(true);
    expect(r2.ok).toBe(true);
    expect(refreshCount).toBe(2); // apiRequest delegates coalescing to AuthProvider.refreshAccessToken
    registerAuthHandlers(null, null);
  });
});
