import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/lib/auth-context";
import LoginPage from "@/app/login/page";
import SettingsPage from "@/app/settings/page";

const replaceMock = vi.fn();
let mockPathname = "/login";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
  usePathname: () => mockPathname,
}));

vi.mock("qrcode", () => ({
  default: {
    toDataURL: vi.fn(async () => "data:image/png;base64,MOCK_QR"),
  },
}));

function makeFakeJwt(claims: Record<string, unknown>): string {
  const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const payload = btoa(JSON.stringify(claims));
  return `${header}.${payload}.sig`;
}

describe("Stage 4 Passkey, MFA Challenge & Security Settings", () => {
  const originalPublicKey = window.PublicKeyCredential;
  const originalCredentials = navigator.credentials;

  beforeEach(() => {
    replaceMock.mockReset();
    mockPathname = "/login";
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    Object.defineProperty(window, "PublicKeyCredential", {
      value: originalPublicKey,
      configurable: true,
    });
    Object.defineProperty(navigator, "credentials", {
      value: originalCredentials,
      configurable: true,
    });
  });

  it("handles unsupported browser and cancelled passkey prompt safely", async () => {
    Object.defineProperty(window, "PublicKeyCredential", {
      value: undefined,
      configurable: true,
    });

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: /Sign in with Passkey/i }));
    expect(
      await screen.findByText(/Passkeys are not supported on this browser/i)
    ).toBeInTheDocument();

    // Now simulate supported browser where user cancels biometric prompt
    Object.defineProperty(window, "PublicKeyCredential", {
      value: function MockPK() {},
      configurable: true,
    });
    Object.defineProperty(navigator, "credentials", {
      value: {
        get: vi.fn(async () => {
          throw new DOMException("Cancelled", "NotAllowedError");
        }),
      },
      configurable: true,
    });

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          challenge_id: "cid-1",
          options: { challenge: "AQID", rpId: "localhost" },
        }),
        { status: 200 }
      )
    );

    fireEvent.click(screen.getByRole("button", { name: /Sign in with Passkey/i }));
    expect(
      await screen.findByText(/Passkey prompt was cancelled or timed out/i)
    ).toBeInTheDocument();
  });

  it("authenticates with WebAuthn passkey assertion without storing tokens in localStorage", async () => {
    Object.defineProperty(window, "PublicKeyCredential", {
      value: function MockPK() {},
      configurable: true,
    });
    Object.defineProperty(navigator, "credentials", {
      value: {
        get: vi.fn(async () => ({
          id: "cred-abc",
          rawId: new Uint8Array([1, 2, 3]).buffer,
          type: "public-key",
          response: {
            clientDataJSON: new Uint8Array([4, 5]).buffer,
            authenticatorData: new Uint8Array([6, 7]).buffer,
            signature: new Uint8Array([8, 9]).buffer,
            userHandle: null,
          },
        })),
      },
      configurable: true,
    });

    const jwt = makeFakeJwt({
      sub: "u-pk",
      role: "analyst",
      amr: ["passkey", "uv"],
      mfa_verified: true,
      mfa_level: "strong",
      mfa_enrollment_required: false,
    });

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/passkeys/authenticate/options")) {
        return new Response(
          JSON.stringify({
            challenge_id: "cid-pass",
            options: { challenge: "AQID", rpId: "localhost" },
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/auth/passkeys/authenticate/verify")) {
        return new Response(
          JSON.stringify({ access_token: jwt, token_type: "bearer", expires_in: 900 }),
          { status: 200 }
        );
      }
      if (url.endsWith("/users/me")) {
        return new Response(
          JSON.stringify({
            id: "u-pk",
            email: "analyst@artha.in",
            role: "analyst",
            status: "active",
            created_at: new Date().toISOString(),
            preferences: {},
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: /Sign in with Passkey/i }));
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/"));
    expect(localStorage.length).toBe(0);
    expect(fetchMock).toHaveBeenCalled();
  });

  it("completes MFA challenge after password login and handles invalid/expired challenges", async () => {
    const fullJwt = makeFakeJwt({
      sub: "u-an",
      role: "analyst",
      amr: ["pwd", "totp"],
      mfa_verified: true,
      mfa_level: "strong",
    });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/login")) {
        return new Response(
          JSON.stringify({
            mfa_required: true,
            mfa_challenge_token: "mfa-chal-tok",
            available_methods: ["totp", "recovery_code"],
            expires_in: 300,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/auth/mfa/verify")) {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, string>;
        if (body.totp_code === "000000") {
          return new Response(
            JSON.stringify({
              error: { code: "INVALID_TOTP_CODE", message: "Invalid code" },
            }),
            { status: 401 }
          );
        }
        return new Response(
          JSON.stringify({ access_token: fullJwt, token_type: "bearer", expires_in: 900 }),
          { status: 200 }
        );
      }
      if (url.endsWith("/users/me")) {
        return new Response(
          JSON.stringify({
            id: "u-an",
            email: "analyst@artha.in",
            role: "analyst",
            status: "active",
            created_at: new Date().toISOString(),
            preferences: {},
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    );

    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: "analyst@artha.in" },
    });
    fireEvent.change(screen.getByLabelText(/^Password$/i), {
      target: { value: "AnalystPass!123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign in to ARTHA$/i }));

    expect(
      await screen.findByText(/Two-Step Verification Required/i)
    ).toBeInTheDocument();

    // Invalid TOTP
    fireEvent.change(screen.getByLabelText(/6-Digit Authenticator Code/i), {
      target: { value: "000000" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Verify & Continue/i }));
    expect(
      await screen.findByText(/Invalid or expired 6-digit authenticator code/i)
    ).toBeInTheDocument();

    // Valid TOTP completes session
    fireEvent.change(screen.getByLabelText(/6-Digit Authenticator Code/i), {
      target: { value: "654321" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Verify & Continue/i }));
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/"));
  });

  it("enforces mandatory MFA enrollment banner in Settings and supports Passkey, TOTP QR & Recovery Codes", async () => {
    mockPathname = "/settings";
    const restrictedJwt = makeFakeJwt({
      sub: "u-an-new",
      role: "analyst",
      amr: ["pwd"],
      mfa_verified: false,
      mfa_level: "none",
      mfa_enrollment_required: true,
    });

    Object.defineProperty(window, "PublicKeyCredential", {
      value: function MockPK() {},
      configurable: true,
    });
    Object.defineProperty(navigator, "credentials", {
      value: {
        create: vi.fn(async () => ({
          id: "new-pk-1",
          rawId: new Uint8Array([1, 2]).buffer,
          type: "public-key",
          response: {
            clientDataJSON: new Uint8Array([3, 4]).buffer,
            attestationObject: new Uint8Array([5, 6]).buffer,
            getTransports: () => ["internal"],
          },
        })),
      },
      configurable: true,
    });

    // Simulate cookie-backed session restoration on /settings
    document.cookie = "artha_csrf_token=csrf-123";

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return new Response(
          JSON.stringify({ access_token: restrictedJwt, token_type: "bearer", expires_in: 900 }),
          { status: 200 }
        );
      }
      if (url.endsWith("/users/me")) {
        return new Response(
          JSON.stringify({
            id: "u-an-new",
            email: "new.analyst@artha.in",
            role: "analyst",
            status: "active",
            created_at: new Date().toISOString(),
            preferences: {},
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/auth/passkeys")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith("/auth/passkeys/register/options")) {
        return new Response(
          JSON.stringify({
            challenge_id: "reg-cid-1",
            options: {
              challenge: "AQID",
              user: { id: "AQID", name: "new.analyst@artha.in" },
              excludeCredentials: [],
            },
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/auth/passkeys/register/verify")) {
        return new Response(
          JSON.stringify({
            id: "pk-row-1",
            credential_id: "new-pk-1",
            device_name: "Work Laptop",
            transports: ["internal"],
            sign_count: 0,
            backup_eligible: false,
            backup_state: false,
            last_used_at: null,
            created_at: new Date().toISOString(),
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/auth/totp/status")) {
        return new Response(JSON.stringify({ enabled: false }), { status: 200 });
      }
      if (url.endsWith("/auth/totp/enroll/start")) {
        return new Response(
          JSON.stringify({
            manual_entry_key: "JBSWY3DPEHPK3PXP",
            provisioning_uri: "otpauth://totp/ARTHA:new.analyst@artha.in?secret=JBSWY3DPEHPK3PXP",
            issuer: "ARTHA",
            account_name: "new.analyst@artha.in",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/auth/totp/enroll/confirm")) {
        return new Response(JSON.stringify({ enabled: true }), { status: 200 });
      }
      if (url.endsWith("/auth/recovery/codes/status")) {
        return new Response(JSON.stringify({ remaining_count: 0 }), { status: 200 });
      }
      if (url.endsWith("/auth/recovery/codes/generate")) {
        return new Response(
          JSON.stringify({
            batch_id: "b-1",
            codes: ["AAAA-BBBB-CCCC", "DDDD-EEEE-FFFF"],
            count: 2,
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });

    render(
      <AuthProvider>
        <SettingsPage />
      </AuthProvider>
    );

    expect(
      await screen.findByText(/Mandatory MFA Enrollment Required \(ANALYST\)/i)
    ).toBeInTheDocument();

    // Register passkey
    fireEvent.change(screen.getByLabelText(/Device \/ Passkey Label/i), {
      target: { value: "Work Laptop" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Register New Passkey/i }));
    expect(
      await screen.findByText(/Passkey registered successfully/i)
    ).toBeInTheDocument();

    // Start TOTP enrollment -> QR & manual key shown
    fireEvent.click(screen.getByRole("button", { name: /Enable Authenticator/i }));
    expect(await screen.findByText("JBSWY3DPEHPK3PXP")).toBeInTheDocument();
    expect(screen.getByAltText("ARTHA Authenticator QR Code")).toBeInTheDocument();

    // Generate recovery codes -> view-once display + clear
    fireEvent.click(screen.getByRole("button", { name: /Generate Codes/i }));
    expect(await screen.findByText("AAAA-BBBB-CCCC")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /I Saved Them \(Clear\)/i }));
    expect(screen.queryByText("AAAA-BBBB-CCCC")).not.toBeInTheDocument();
  });
});
