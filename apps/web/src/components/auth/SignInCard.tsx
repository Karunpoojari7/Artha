"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import {
  ChevronRight,
  Eye,
  EyeOff,
  Fingerprint,
  Loader2,
  Lock,
  Mail,
} from "lucide-react";
import { ArthaLogo } from "@/components/ArthaLogo";
import { ForgotPasswordFlow } from "@/components/ForgotPasswordFlow";
import { MfaChallengeStep } from "@/components/MfaChallengeStep";
import { OtpVerification } from "@/components/OtpVerification";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";
import { mapAuthErrorMessage } from "@/lib/auth-errors";
import {
  isWebAuthnSupported,
  mapWebAuthnBrowserError,
  prepareAuthenticationOptions,
  serializeAuthenticationCredential,
} from "@/lib/webauthn";

type AuthMethod = "password" | "email";

export function SignInCard() {
  const { login, completeMfaLogin, completeTokenLogin, sessionExpired } = useAuth();
  const router = useRouter();

  const [method, setMethod] = useState<AuthMethod>("password");
  const [email, setEmail] = useState("");
  const [otpEmail, setOtpEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberSession, setRememberSession] = useState(false);

  const [forgotPasswordMode, setForgotPasswordMode] = useState(false);
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [recoveryCode, setRecoveryCode] = useState("");

  const [mfaStep, setMfaStep] = useState<{
    token: string;
    methods: string[];
  } | null>(null);

  const [otpStep, setOtpStep] = useState<{
    target: string;
    masked: string;
    cooldown: number;
    expiresIn: number;
  } | null>(null);

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const routeAfterAuth = (termsAccepted?: string | null, role?: string) => {
    if (!termsAccepted && (role ?? "").toLowerCase() === "customer") {
      router.replace("/setup");
    } else {
      router.replace("/");
    }
  };

  const handlePasskeySignIn = async () => {
    if (submitting) return;
    setError(null);
    if (!isWebAuthnSupported()) {
      setError(
        "Passkeys are not supported on this browser or device. Use Email & Password, Google, or Email OTP."
      );
      return;
    }
    setSubmitting(true);
    try {
      const scopedId = email.trim() || otpEmail.trim() || undefined;
      const optRes = await apiRequest<{
        challenge_id: string;
        options: Record<string, unknown>;
      }>("/auth/passkeys/authenticate/options", {
        method: "POST",
        body: scopedId ? { identifier: scopedId } : {},
      });

      const publicKey = prepareAuthenticationOptions(optRes.options);
      const cred = (await navigator.credentials.get({
        publicKey,
      })) as PublicKeyCredential | null;

      if (!cred) {
        setError("Passkey authentication was cancelled.");
        return;
      }

      const assertion = serializeAuthenticationCredential(cred);
      const tokens = await apiRequest<{
        access_token: string;
        refresh_token?: string | null;
      }>("/auth/passkeys/authenticate/verify", {
        method: "POST",
        body: {
          challenge_id: optRes.challenge_id,
          credential: assertion,
        },
      });
      const profile = await completeTokenLogin(tokens.access_token, tokens.refresh_token);
      routeAfterAuth(profile.terms_accepted_version, profile.role);
    } catch (err) {
      if (err instanceof DOMException) {
        setError(mapWebAuthnBrowserError(err));
      } else {
        setError(mapAuthErrorMessage(err, "passkey"));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleGoogleSignIn = async () => {
    if (submitting) return;
    setError(null);
    setSubmitting(true);
    try {
      const redirectUri = `${window.location.origin}/auth/google/callback`;
      const res = await apiRequest<{ authorization_url?: string }>(
        `/auth/google/start?redirect_uri=${encodeURIComponent(redirectUri)}`
      );
      if (!res.authorization_url || !res.authorization_url.startsWith("https://")) {
        setError("Google authorization URL could not be initialized.");
        setSubmitting(false);
        return;
      }
      window.location.assign(res.authorization_url);
    } catch (err) {
      setError(mapAuthErrorMessage(err, "google"));
      setSubmitting(false);
    }
  };

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);

    const normalizedEmail = email.trim().toLowerCase();
    if (!normalizedEmail || !normalizedEmail.includes("@") || !password) {
      setError("Enter a valid email address and password.");
      return;
    }

    setSubmitting(true);
    try {
      if (recoveryMode) {
        if (!recoveryCode.trim()) {
          setError("Enter a single-use recovery code.");
          return;
        }
        const tokens = await apiRequest<{
          access_token: string;
          refresh_token?: string | null;
        }>("/auth/recovery/verify-code", {
          method: "POST",
          body: {
            identifier: normalizedEmail,
            password,
            recovery_code: recoveryCode.trim(),
            revoke_lost_passkeys: true,
          },
        });
        const profile = await completeTokenLogin(tokens.access_token, tokens.refresh_token);
        routeAfterAuth(profile.terms_accepted_version, profile.role);
        return;
      }

      const outcome = await login(normalizedEmail, password);
      if (outcome.mfaRequired) {
        setMfaStep({
          token: outcome.mfaChallengeToken,
          methods: outcome.availableMethods,
        });
        return;
      }
      router.replace("/");
    } catch (err) {
      setError(mapAuthErrorMessage(err, recoveryMode ? "recovery" : "password"));
    } finally {
      setSubmitting(false);
    }
  };

  const requestEmailOtp = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (submitting) return;
    setError(null);

    const normalized = otpEmail.trim().toLowerCase();
    if (!normalized || !normalized.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await apiRequest<{
        cooldown_seconds?: number;
        expires_in_seconds?: number;
      }>("/auth/otp/email/request", {
        method: "POST",
        body: { email: normalized, purpose: "login" },
      });
      setOtpStep({
        target: normalized,
        masked: normalized,
        cooldown: res.cooldown_seconds ?? 45,
        expiresIn: res.expires_in_seconds ?? 300,
      });
    } catch (err) {
      setError(mapAuthErrorMessage(err, "email"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="z-10 flex justify-center lg:col-span-5 lg:justify-end">
      <div className="w-full max-w-[440px] rounded-[24px] border border-white/90 bg-white/94 p-8 shadow-[0_24px_60px_-12px_rgba(10,88,202,0.16)] backdrop-blur-xl">
        {/* Centered Card Header */}
        <div className="flex flex-col items-center text-center">
          <div className="flex items-center gap-2">
            <ArthaLogo variant="mark" size="sm" theme="light" />
            <span className="font-display text-lg font-extrabold tracking-wider text-[#0B1B3B]">
              ARTHA
            </span>
          </div>
          <h2 className="font-display mt-3 text-[26px] font-bold tracking-tight text-[#0B1B3B]">
            Welcome to ARTHA
          </h2>
          <p className="mt-1 text-[13.5px] text-slate-500">
            Your Money. Your Intelligence. Sign in to continue.
          </p>
        </div>

        {sessionExpired ? (
          <div
            role="alert"
            className="mt-5 rounded-xl border border-[#F5D7A1] bg-[#FEF7EB] px-3.5 py-2.5 text-xs text-[#8A5A11]"
          >
            Your session expired or was signed out. Please authenticate again.
          </div>
        ) : null}

        {forgotPasswordMode ? (
          <div className="mt-6">
            <ForgotPasswordFlow
              initialEmail={email || otpEmail}
              onBackToLogin={(prefill) => {
                setForgotPasswordMode(false);
                if (prefill) {
                  setEmail(prefill);
                  setMethod("password");
                }
                setError(null);
              }}
            />
          </div>
        ) : mfaStep ? (
          <div className="mt-6">
            <MfaChallengeStep
              variant="light"
              availableMethods={mfaStep.methods}
              onVerify={async (factor) => {
                const profile = await completeMfaLogin(mfaStep.token, factor);
                routeAfterAuth(profile.terms_accepted_version, profile.role);
              }}
              onCancel={() => {
                setMfaStep(null);
                setError(null);
              }}
            />
          </div>
        ) : otpStep ? (
          <div className="mt-6">
            <OtpVerification
              variant="light"
              channel="email"
              maskedTarget={otpStep.masked}
              cooldownSeconds={otpStep.cooldown}
              expiresInSeconds={otpStep.expiresIn}
              onVerify={async (code) => {
                const tokens = await apiRequest<{
                  access_token: string;
                  refresh_token?: string | null;
                }>("/auth/otp/email/verify", {
                  method: "POST",
                  body: { email: otpStep.target, code, purpose: "login" },
                });
                const profile = await completeTokenLogin(
                  tokens.access_token,
                  tokens.refresh_token
                );
                routeAfterAuth(profile.terms_accepted_version, profile.role);
              }}
              onResend={async () => {
                const res = await apiRequest<{
                  cooldown_seconds?: number;
                  expires_in_seconds?: number;
                }>("/auth/otp/email/request", {
                  method: "POST",
                  body: { email: otpStep.target, purpose: "login" },
                });
                setOtpStep((prev) =>
                  prev
                    ? {
                        ...prev,
                        cooldown: res.cooldown_seconds ?? 45,
                        expiresIn: res.expires_in_seconds ?? 300,
                      }
                    : null
                );
              }}
              onBack={() => {
                setOtpStep(null);
                setError(null);
              }}
            />
          </div>
        ) : (
          <>
            {/* Primary Federated Auth Buttons */}
            <div className="mt-6 space-y-3">
              <button
                type="button"
                disabled={submitting}
                onClick={() => void handlePasskeySignIn()}
                className="flex h-11 w-full items-center justify-between rounded-xl bg-gradient-to-r from-[#0A58CA] to-[#1D6FF2] px-4 text-sm font-semibold text-white shadow-md shadow-blue-600/20 transition hover:brightness-105 focus:outline-none focus:ring-4 focus:ring-blue-500/20 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <span className="w-4" aria-hidden="true" />
                <span className="inline-flex items-center gap-2">
                  <Fingerprint className="h-4 w-4" />
                  <span>Sign in with Passkey</span>
                </span>
                <ChevronRight className="h-4 w-4 text-white/85" />
              </button>

              <button
                type="button"
                disabled={submitting}
                onClick={() => void handleGoogleSignIn()}
                className="flex h-11 w-full items-center justify-between rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold text-[#0B1B3B] transition hover:bg-slate-50 focus:outline-none focus:ring-4 focus:ring-blue-500/10 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <span className="w-4" aria-hidden="true" />
                <span className="inline-flex items-center gap-2.5">
                  <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden="true">
                    <path
                      fill="#4285F4"
                      d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
                    />
                    <path
                      fill="#34A853"
                      d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
                    />
                    <path
                      fill="#FBBC05"
                      d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
                    />
                    <path
                      fill="#EA4335"
                      d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
                    />
                  </svg>
                  <span>Continue with Google</span>
                </span>
                <ChevronRight className="h-4 w-4 text-slate-400" />
              </button>
            </div>

            {/* Divider */}
            <div className="relative my-5">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-slate-200" />
              </div>
              <div className="relative flex justify-center text-[11px] font-semibold uppercase tracking-wider">
                <span className="bg-white px-3 text-slate-400">
                  OR SIGN IN WITH EMAIL
                </span>
              </div>
            </div>

            {/* Segmented Auth Mode Tabs */}
            <div
              role="tablist"
              aria-label="Email Sign-in Method"
              className="mb-5 grid grid-cols-2 gap-1 rounded-xl bg-[#F1F5F9] p-1"
            >
              <button
                type="button"
                role="tab"
                aria-selected={method === "password"}
                onClick={() => {
                  setMethod("password");
                  setError(null);
                }}
                className={`flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs transition ${
                  method === "password"
                    ? "bg-[#DCEBFF] font-semibold text-[#0A58CA] shadow-sm"
                    : "font-medium text-slate-600 hover:text-[#0B1B3B]"
                }`}
              >
                <Mail className="h-3.5 w-3.5" />
                <span>Email &amp; Password</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={method === "email"}
                onClick={() => {
                  setMethod("email");
                  setError(null);
                }}
                className={`flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs transition ${
                  method === "email"
                    ? "bg-[#DCEBFF] font-semibold text-[#0A58CA] shadow-sm"
                    : "font-medium text-slate-600 hover:text-[#0B1B3B]"
                }`}
              >
                <Mail className="h-3.5 w-3.5" />
                <span>Email OTP</span>
              </button>
            </div>

            {method === "password" ? (
              <form onSubmit={(e) => void handlePasswordSubmit(e)} className="space-y-4">
                <div>
                  <label
                    htmlFor="login-email"
                    className="block text-xs font-semibold text-[#0B1B3B]"
                  >
                    Email Address
                  </label>
                  <div className="relative mt-1.5">
                    <Mail className="pointer-events-none absolute left-3.5 top-3.5 h-4 w-4 text-slate-400" />
                    <input
                      id="login-email"
                      type="email"
                      autoComplete="username"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="Enter your email"
                      className="h-11 w-full rounded-xl border border-slate-300 bg-white pl-10 pr-4 text-sm text-[#0B1B3B] placeholder-slate-400 outline-none transition focus:border-[#0A58CA] focus:ring-4 focus:ring-blue-500/10"
                    />
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="login-password"
                    className="block text-xs font-semibold text-[#0B1B3B]"
                  >
                    Password
                  </label>
                  <div className="relative mt-1.5">
                    <Lock className="pointer-events-none absolute left-3.5 top-3.5 h-4 w-4 text-slate-400" />
                    <input
                      id="login-password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="current-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your password"
                      className="h-11 w-full rounded-xl border border-slate-300 bg-white pl-10 pr-10 text-sm text-[#0B1B3B] placeholder-slate-400 outline-none transition focus:border-[#0A58CA] focus:ring-4 focus:ring-blue-500/10"
                    />
                    <button
                      type="button"
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute right-3 top-3 text-slate-400 transition hover:text-[#0B1B3B]"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                </div>

                {recoveryMode ? (
                  <div>
                    <label
                      htmlFor="recovery-code-input"
                      className="block text-xs font-semibold text-[#0B1B3B]"
                    >
                      Single-Use Recovery Code
                    </label>
                    <input
                      id="recovery-code-input"
                      type="text"
                      value={recoveryCode}
                      onChange={(e) => setRecoveryCode(e.target.value)}
                      placeholder="XXXX-XXXX-XXXX"
                      autoComplete="one-time-code"
                      className="mt-1.5 h-11 w-full rounded-xl border border-slate-300 bg-white px-4 font-mono text-sm uppercase tracking-wider text-[#0B1B3B] placeholder-slate-400 outline-none transition focus:border-[#0A58CA] focus:ring-4 focus:ring-blue-500/10"
                    />
                  </div>
                ) : null}

                {/* Utility Row */}
                <div className="flex items-center justify-between text-xs">
                  <label className="inline-flex cursor-pointer items-center gap-2 text-[#334155]">
                    <input
                      type="checkbox"
                      checked={rememberSession}
                      onChange={(e) => setRememberSession(e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-slate-300 accent-[#0A58CA]"
                    />
                    <span>Remember me</span>
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setForgotPasswordMode(true);
                      setError(null);
                    }}
                    className="font-semibold text-[#0A58CA] hover:underline"
                  >
                    Forgot password?
                  </button>
                </div>

                {error ? (
                  <div
                    role="alert"
                    className="rounded-xl border border-[#F3C1C4] bg-[#FDF0F1] px-3 py-2 text-xs text-[#A52931]"
                  >
                    {error}
                  </div>
                ) : null}

                <button
                  type="submit"
                  disabled={submitting}
                  className="mt-5 flex h-12 w-full items-center justify-between rounded-xl bg-gradient-to-r from-[#0A58CA] to-[#1D6FF2] px-5 text-sm font-semibold text-white shadow-lg shadow-blue-600/25 transition hover:brightness-105 focus:outline-none focus:ring-4 focus:ring-blue-500/25 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <span className="w-4" aria-hidden="true" />
                  <span className="inline-flex items-center gap-2">
                    {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                    <span>
                      {submitting
                        ? "Authenticating..."
                        : recoveryMode
                          ? "Recover Account"
                          : "Sign in to ARTHA"}
                    </span>
                  </span>
                  <ChevronRight className="h-4 w-4 text-white/85" />
                </button>

                <div className="mt-5 text-center text-xs text-slate-500">
                  <button
                    type="button"
                    onClick={() => {
                      setRecoveryMode((v) => !v);
                      setError(null);
                    }}
                    className="hover:text-[#0B1B3B]"
                  >
                    {recoveryMode ? (
                      <span>Back to standard sign-in</span>
                    ) : (
                      <>
                        Lost your passkey? Use{" "}
                        <span className="font-semibold text-[#0A58CA] hover:underline">
                          recovery code
                        </span>
                      </>
                    )}
                  </button>
                </div>
              </form>
            ) : (
              <form onSubmit={(e) => void requestEmailOtp(e)} className="space-y-4">
                <div>
                  <label
                    htmlFor="otp-email"
                    className="block text-xs font-semibold text-[#0B1B3B]"
                  >
                    Email Address
                  </label>
                  <div className="relative mt-1.5">
                    <Mail className="pointer-events-none absolute left-3.5 top-3.5 h-4 w-4 text-slate-400" />
                    <input
                      id="otp-email"
                      type="email"
                      autoComplete="email"
                      value={otpEmail}
                      onChange={(e) => setOtpEmail(e.target.value)}
                      placeholder="Enter your email"
                      className="h-11 w-full rounded-xl border border-slate-300 bg-white pl-10 pr-4 text-sm text-[#0B1B3B] placeholder-slate-400 outline-none transition focus:border-[#0A58CA] focus:ring-4 focus:ring-blue-500/10"
                    />
                  </div>
                  <p className="mt-1.5 text-[11px] text-slate-500">
                    We will send a 6-digit single-use verification code to your email.
                  </p>
                </div>

                {error ? (
                  <div
                    role="alert"
                    className="rounded-xl border border-[#F3C1C4] bg-[#FDF0F1] px-3 py-2 text-xs text-[#A52931]"
                  >
                    {error}
                  </div>
                ) : null}

                <button
                  type="submit"
                  disabled={submitting}
                  className="mt-5 flex h-12 w-full items-center justify-between rounded-xl bg-gradient-to-r from-[#0A58CA] to-[#1D6FF2] px-5 text-sm font-semibold text-white shadow-lg shadow-blue-600/25 transition hover:brightness-105 focus:outline-none focus:ring-4 focus:ring-blue-500/25 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <span className="w-4" aria-hidden="true" />
                  <span className="inline-flex items-center gap-2">
                    {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                    <span>{submitting ? "Sending OTP..." : "Send Email OTP"}</span>
                  </span>
                  <ChevronRight className="h-4 w-4 text-white/85" />
                </button>
              </form>
            )}
          </>
        )}
      </div>
    </section>
  );
}
