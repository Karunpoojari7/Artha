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
    expect(mapAuthErrorMessage(new TypeError("Failed to fetch"), "password")).toBe(
      "Network unavailable. Check your connection and try again."
    );
    expect(mapAuthErrorMessage(new Error("ECONNREFUSED"), "password")).toBe(
      "Authentication service unavailable."
    );
  });

  it("removes mobile-number login UI and supports complete Forgot Password flow", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/password-reset/request")) {
        return new Response(
          JSON.stringify({
            status: "otp_sent",
            message: "Sent",
            expires_in_seconds: 300,
            cooldown_seconds: 45,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/auth/password-reset/confirm")) {
        return new Response(
          JSON.stringify({
            status: "password_reset",
            message: "Your password has been updated and active sessions were revoked.",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginPage />);

    // Mobile-number login / Mobile OTP tab must not exist on web login
    expect(screen.queryByRole("tab", { name: /Mobile/i })).toBeNull();
    expect(screen.queryByLabelText(/Mobile Number/i)).toBeNull();
    expect(screen.getByRole("button", { name: /Sign in with Passkey/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Continue with Google/i })).toBeInTheDocument();

    // Open Forgot Password flow
    fireEvent.click(screen.getByRole("button", { name: /Forgot password\?/i }));
    fireEvent.change(screen.getByLabelText(/Registered Email Address/i), {
      target: { value: "analyst@artha.in" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send Reset OTP/i }));

    expect(await screen.findByLabelText(/6-Digit Reset OTP/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/6-Digit Reset OTP/i), {
      target: { value: "123456" },
    });
    fireEvent.change(screen.getByLabelText(/^New Password$/i), {
      target: { value: "NewStrongPass!99" },
    });
    fireEvent.change(screen.getByLabelText(/Confirm New Password/i), {
      target: { value: "NewStrongPass!99" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Reset Password$/i }));

    expect(await screen.findByText(/Password Updated/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Return to Sign In/i }));
    expect(screen.getByRole("button", { name: /Sign in to ARTHA/i })).toBeInTheDocument();
  });

  it("starts with empty email/password, toggles visibility, triggers recovery, and navigates on Google OIDC", async () => {
    const assignMock = vi.fn();
    Object.defineProperty(window, "location", {
      value: { ...window.location, origin: "http://127.0.0.1:3000", assign: assignMock },
      configurable: true,
    });

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/auth/google/start")) {
        return new Response(
          JSON.stringify({
            authorization_url: "https://accounts.google.com/o/oauth2/v2/auth?state=st-1&code_challenge_method=S256",
            state: "st-1",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/auth/recovery/verify-code")) {
        return new Response(
          JSON.stringify({ access_token: "acc-rec", refresh_token: "ref-rec" }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginPage />);

    const emailEl = screen.getByLabelText(/Email Address/i) as HTMLInputElement;
    const pwEl = screen.getByLabelText(/^Password$/i) as HTMLInputElement;
    expect(emailEl.value).toBe("");
    expect(pwEl.value).toBe("");
    expect(emailEl.getAttribute("autocomplete")).toBe("username");
    expect(pwEl.getAttribute("autocomplete")).toBe("current-password");

    // Password visibility toggle
    expect(pwEl.type).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: /Show password/i }));
    expect(pwEl.type).toBe("text");

    // Lost-passkey recovery toggle
    fireEvent.click(screen.getByRole("button", { name: /Lost your passkey\? Use recovery code/i }));
    expect(screen.getByLabelText(/Single-Use Recovery Code/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Back to standard sign-in/i }));

    // Google Sign-In calls /auth/google/start and navigates to Google
    fireEvent.click(screen.getByRole("button", { name: /Continue with Google/i }));
    await vi.waitFor(() => {
      expect(assignMock).toHaveBeenCalledWith(
        "https://accounts.google.com/o/oauth2/v2/auth?state=st-1&code_challenge_method=S256"
      );
    });
  });
});