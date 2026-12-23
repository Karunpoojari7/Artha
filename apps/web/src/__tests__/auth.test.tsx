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

    fireEvent.change(screen.getByLabelText(/Email or Phone Identifier/i), {
      target: { value: "analyst@artha.in" },
    });
    fireEvent.change(screen.getByLabelText(/Password/i), {
      target: { value: "SecurePass!123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign in/i }));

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

    fireEvent.change(screen.getByLabelText(/Email or Phone Identifier/i), {
      target: { value: "analyst@artha.in" },
    });
    fireEvent.change(screen.getByLabelText(/Password/i), {
      target: { value: "wrong" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign in/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Invalid credentials"
    );
  });
});
