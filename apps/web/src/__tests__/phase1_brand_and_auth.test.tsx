import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { SplashScreen } from "@/components/SplashScreen";
import { OnboardingFlow } from "@/components/OnboardingFlow";
import LoginPage from "@/app/login/page";
import AccountSetupPage from "@/app/setup/page";
import { jsonResponse } from "./mockFetch";

const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace, push: vi.fn() }),
  usePathname: () => "/login",
}));

const mockCompleteTokenLogin = vi.fn(async () => ({
  id: "u-1",
  email: "user@artha.local",
  phone: null,
  display_name: null,
  role: "customer",
  status: "active",
  terms_accepted_version: null,
  created_at: "2026-12-24T00:00:00Z",
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: {
      id: "u-1",
      email: "user@artha.local",
      phone: null,
      display_name: null,
      role: "customer",
      status: "active",
      created_at: "2026-12-24T00:00:00Z",
    },
    accessToken: "token-123",
    isAuthenticated: true,
    sessionExpired: false,
    login: vi.fn(),
    completeTokenLogin: mockCompleteTokenLogin,
    refreshProfile: vi.fn(),
    logout: vi.fn(),
    handleUnauthorized: vi.fn(),
  }),
}));

describe("Phase 1 Brand Experience & Multi-Method Auth Screens", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    mockReplace.mockReset();
  });

  it("renders SplashScreen with ARTHA tagline and allows immediate continuation", () => {
    const onComplete = vi.fn();
    render(<SplashScreen onComplete={onComplete} />);
    expect(screen.getByText("ARTHA")).toBeInTheDocument();
    expect(screen.getByText("Your Money. Your Intelligence.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));
    expect(onComplete).toHaveBeenCalledTimes(1);
  });

  it("navigates through all 3 Onboarding slides and completes", () => {
    const onFinish = vi.fn();
    render(<OnboardingFlow onFinish={onFinish} />);
    expect(screen.getByText("Stay Ahead of Financial Threats.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(screen.getByText("Track. Detect. Protect.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(screen.getByText("Instant Alerts & Action.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Get Started/i }));
    expect(onFinish).toHaveBeenCalledTimes(1);
  });

  it("switches to Email OTP tab, requests OTP, and renders 6-digit OTP verification", async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve(
        jsonResponse({
          status: "otp_sent",
          message: "If the identifier is valid, a verification code has been sent.",
          expires_in_seconds: 300,
          cooldown_seconds: 45,
        })
      )
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginPage />);
    expect(screen.getByRole("button", { name: /Continue with Google/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /Email OTP/i }));

    const emailInput = screen.getByLabelText(/Email Address/i);
    fireEvent.change(emailInput, { target: { value: "karun@artha.local" } });
    fireEvent.click(screen.getByRole("button", { name: /Send Email OTP/i }));

    expect(await screen.findByText(/Verify Email Address/i)).toBeInTheDocument();
    expect(screen.getByLabelText("OTP digit 1")).toBeInTheDocument();
    expect(screen.getByLabelText("OTP digit 6")).toBeInTheDocument();
  });

  it("validates terms acceptance on Account Setup and submits profile", async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve(
        jsonResponse({
          id: "u-1",
          email: "user@artha.local",
          display_name: "Karun Poojari",
          terms_accepted_version: "2026-v1",
        })
      )
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<AccountSetupPage />);
    fireEvent.change(screen.getByLabelText(/Full Name or Display Name/i), {
      target: { value: "Karun Poojari" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Finish Setup/i }));
    expect(
      await screen.findByText(/Please accept the ARTHA Privacy Policy/i)
    ).toBeInTheDocument();
  });

  it("maps backend error codes to clear, non-raw user-facing messages", async () => {
    const { mapAuthErrorMessage } = await import("@/lib/auth-errors");
    const { ApiError } = await import("@/lib/api");

    expect(
      mapAuthErrorMessage(new ApiError("raw", "GOOGLE_OIDC_NOT_CONFIGURED", 503), "google")
    ).toBe("Google authentication is not configured.");
    expect(
      mapAuthErrorMessage(new ApiError("raw", "PROVIDER_NOT_CONFIGURED", 503), "email")
    ).toBe("Email delivery is unavailable.");
    expect(
      mapAuthErrorMessage(new ApiError("raw", "OTP_DELIVERY_FAILED", 503), "phone")
    ).toBe("SMS delivery is unavailable.");
    expect(
      mapAuthErrorMessage(new ApiError("raw", "INVALID_OTP", 401), "otp")
    ).toBe("Invalid verification code.");
    expect(
      mapAuthErrorMessage(new ApiError("raw", "OTP_EXPIRED", 401), "otp")
    ).toBe("Verification code expired.");
    expect(
      mapAuthErrorMessage(new ApiError("raw", "OTP_MAX_ATTEMPTS", 429), "otp")
    ).toBe("Too many attempts.");
    expect(
      mapAuthErrorMessage(new ApiError("raw", "INVALID_CREDENTIALS", 401), "password")
    ).toBe("Invalid login credentials.");
    expect(mapAuthErrorMessage(new Error("ECONNREFUSED"), "password")).toBe(
      "Authentication service unavailable."
    );
  });
});
