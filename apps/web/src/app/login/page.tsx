"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { KeyRound, Lock, Mail, Phone, ShieldCheck, Sparkles } from "lucide-react";
import { ArthaLogo } from "@/components/ArthaLogo";
import { OtpVerification } from "@/components/OtpVerification";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";

type AuthMethod = "phone" | "email" | "password";

export default function LoginPage() {
  const { login, completeTokenLogin, sessionExpired } = useAuth();
  const router = useRouter();

  const [method, setMethod] = useState<AuthMethod>("password");
  const [countryCode, setCountryCode] = useState("+91");
  const [phoneInput, setPhoneInput] = useState("");
  const [emailInput, setEmailInput] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");

  const [otpStep, setOtpStep] = useState<{
    channel: "phone" | "email";
    target: string;
    masked: string;
    cooldown: number;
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

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!identifier.trim() || !password) {
      setError("Enter both your email/phone identifier and password.");
      return;
    }
    setSubmitting(true);
    try {
      await login(identifier.trim(), password);
      router.replace("/");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to reach ARTHA GUARD authentication service."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const requestPhoneOtp = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setError(null);
    if (!phoneInput.trim()) {
      setError("Enter a valid mobile number.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiRequest<{ cooldown_seconds: number }>(
        "/auth/otp/phone/request",
        {
          method: "POST",
          body: { phone: phoneInput.trim(), country_code: countryCode },
        }
      );
      const digitsOnly = phoneInput.replace(/\D/g, "");
      const tail = digitsOnly.slice(-4) || digitsOnly;
      setOtpStep({
        channel: "phone",
        target: phoneInput.trim(),
        masked: `${countryCode} ******${tail}`,
        cooldown: res.cooldown_seconds ?? 45,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to send SMS code.");
    } finally {
      setSubmitting(false);
    }
  };

  const requestEmailOtp = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setError(null);
    if (!emailInput.trim()) {
      setError("Enter a valid email address.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiRequest<{ cooldown_seconds: number }>(
        "/auth/otp/email/request",
        {
          method: "POST",
          body: { email: emailInput.trim() },
        }
      );
      setOtpStep({
        channel: "email",
        target: emailInput.trim(),
        masked: emailInput.trim(),
        cooldown: res.cooldown_seconds ?? 45,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to send email code.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleGoogleSignIn = async () => {
    setError(null);
    setSubmitting(true);
    try {
      const redirectUri = `${window.location.origin}/auth/google/callback`;
      const res = await apiRequest<{ authorization_url: string }>(
        `/auth/google/start?redirect_uri=${encodeURIComponent(redirectUri)}`
      );
      window.location.assign(res.authorization_url);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Google Sign-In is unavailable right now."
      );
      setSubmitting(false);
    }
  };

  return (
    <div
      className="flex min-h-screen flex-col items-center justify-center px-4 py-8"
      style={{
        background:
          "linear-gradient(160deg, #E8F6FF 0%, #F8FAFC 55%, #E6FCF7 100%)",
      }}
    >
      <div className="w-full max-w-md rounded-3xl border border-[#D9E8F5] bg-white p-8 shadow-lg">
        <div className="flex items-center justify-between">
          <div>
            <ArthaLogo variant="horizontal" size="sm" />
            <h1 className="sr-only">ARTHA Analyst Console</h1>
          </div>
          <Link
            href="/welcome"
            className="inline-flex items-center gap-1 rounded-full bg-[#E8F6FF] px-2.5 py-1 text-[11px] font-semibold text-[#0B3D91] hover:bg-[#D9E8F5]"
          >
            <Sparkles className="h-3 w-3" />
            <span>Tour</span>
          </Link>
        </div>

        {sessionExpired ? (
          <div
            role="status"
            className="mt-4 rounded-xl border border-[#F59F0B]/40 bg-[#F59F0B]/10 px-3 py-2 text-xs text-[#102344]"
          >
            Your session expired or was revoked. Please sign in again.
          </div>
        ) : null}

        {otpStep ? (
          <div className="mt-6">
            <OtpVerification
              channel={otpStep.channel}
              maskedTarget={otpStep.masked}
              cooldownSeconds={otpStep.cooldown}
              onBack={() => {
                setOtpStep(null);
                setError(null);
              }}
              onResend={async () => {
                if (otpStep.channel === "phone") {
                  await requestPhoneOtp();
                } else {
                  await requestEmailOtp();
                }
              }}
              onVerify={async (code) => {
                const endpoint =
                  otpStep.channel === "phone"
                    ? "/auth/otp/phone/verify"
                    : "/auth/otp/email/verify";
                const payload =
                  otpStep.channel === "phone"
                    ? { phone: otpStep.target, country_code: countryCode, code }
                    : { email: otpStep.target, code };
                const tokens = await apiRequest<{
                  access_token: string;
                  refresh_token: string;
                }>(endpoint, { method: "POST", body: payload });
                const profile = await completeTokenLogin(
                  tokens.access_token,
                  tokens.refresh_token
                );
                window.setTimeout(() => {
                  routeAfterAuth(profile.terms_accepted_version, profile.role);
                }, 450);
              }}
            />
          </div>
        ) : (
          <>
            <div className="mt-6">
              <h2 className="font-display text-xl font-bold text-[#102344]">
                Welcome to ARTHA
              </h2>
              <p className="mt-1 text-xs text-[#63748B]">
                Your Money. Your Intelligence. Choose a verified sign-in method.
              </p>
            </div>

            {/* Method A: Google OIDC (PKCE) */}
            <button
              type="button"
              disabled={submitting}
              onClick={() => void handleGoogleSignIn()}
              className="mt-5 flex w-full items-center justify-center gap-2.5 rounded-xl border border-[#D9E8F5] bg-white px-4 py-2.5 text-sm font-semibold text-[#102344] shadow-xs transition hover:bg-[#E8F6FF]/60 disabled:opacity-55"
            >
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#E8F6FF] text-xs font-bold text-[#0B3D91]">
                G
              </span>
              <span>Continue with Google</span>
            </button>

            <div className="my-4 flex items-center gap-3 text-[11px] text-[#63748B]">
              <div className="h-px flex-1 bg-[#D9E8F5]" />
              <span>or sign in with</span>
              <div className="h-px flex-1 bg-[#D9E8F5]" />
            </div>

            {/* Method Switcher: Phone OTP | Email OTP | Password */}
            <div
              role="tablist"
              aria-label="Authentication methods"
              className="grid grid-cols-3 gap-1 rounded-xl bg-[#E8F6FF] p-1 text-xs font-medium"
            >
              <button
                type="button"
                role="tab"
                aria-selected={method === "phone"}
                onClick={() => {
                  setMethod("phone");
                  setError(null);
                }}
                className={`flex items-center justify-center gap-1 rounded-lg py-1.5 transition ${
                  method === "phone"
                    ? "bg-white text-[#0B3D91] shadow-xs"
                    : "text-[#63748B] hover:text-[#102344]"
                }`}
              >
                <Phone className="h-3.5 w-3.5" />
                <span>Mobile</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={method === "email"}
                onClick={() => {
                  setMethod("email");
                  setError(null);
                }}
                className={`flex items-center justify-center gap-1 rounded-lg py-1.5 transition ${
                  method === "email"
                    ? "bg-white text-[#0B3D91] shadow-xs"
                    : "text-[#63748B] hover:text-[#102344]"
                }`}
              >
                <Mail className="h-3.5 w-3.5" />
                <span>Email OTP</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={method === "password"}
                onClick={() => {
                  setMethod("password");
                  setError(null);
                }}
                className={`flex items-center justify-center gap-1 rounded-lg py-1.5 transition ${
                  method === "password"
                    ? "bg-white text-[#0B3D91] shadow-xs"
                    : "text-[#63748B] hover:text-[#102344]"
                }`}
              >
                <KeyRound className="h-3.5 w-3.5" />
                <span>Password</span>
              </button>
            </div>

            {method === "phone" ? (
              <form onSubmit={(e) => void requestPhoneOtp(e)} className="mt-4 space-y-4">
                <div>
                  <label
                    htmlFor="phone-number"
                    className="block text-xs font-medium text-[#102344]"
                  >
                    Mobile Number
                  </label>
                  <div className="mt-1 flex gap-2">
                    <select
                      aria-label="Country code"
                      value={countryCode}
                      onChange={(e) => setCountryCode(e.target.value)}
                      className="rounded-xl border border-[#D9E8F5] bg-[#E8F6FF]/40 px-2.5 py-2 text-sm font-medium text-[#102344] focus:border-[#0B3D91] focus:outline-none"
                    >
                      <option value="+91">+91 (IN)</option>
                      <option value="+1">+1 (US)</option>
                      <option value="+44">+44 (UK)</option>
                      <option value="+65">+65 (SG)</option>
                      <option value="+971">+971 (AE)</option>
                    </select>
                    <input
                      id="phone-number"
                      type="tel"
                      inputMode="tel"
                      value={phoneInput}
                      onChange={(e) => setPhoneInput(e.target.value)}
                      placeholder="9876543210"
                      className="block flex-1 rounded-xl border border-[#D9E8F5] px-3 py-2 text-sm text-[#102344] placeholder:text-[#63748B]/70 focus:border-[#0B3D91] focus:outline-none focus:ring-2 focus:ring-[#3BA7F2]/30"
                      required
                    />
                  </div>
                </div>
                {error ? (
                  <div
                    role="alert"
                    className="rounded-xl border border-[#DC4545]/30 bg-[#DC4545]/10 px-3 py-2 text-xs text-[#DC4545]"
                  >
                    {error}
                  </div>
                ) : null}
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#0B3D91] px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-[#093277] disabled:opacity-60"
                >
                  <Phone className="h-4 w-4" />
                  <span>{submitting ? "Sending code..." : "Send Mobile OTP"}</span>
                </button>
              </form>
            ) : null}

            {method === "email" ? (
              <form onSubmit={(e) => void requestEmailOtp(e)} className="mt-4 space-y-4">
                <div>
                  <label
                    htmlFor="otp-email"
                    className="block text-xs font-medium text-[#102344]"
                  >
                    Email Address
                  </label>
                  <input
                    id="otp-email"
                    type="email"
                    autoComplete="email"
                    value={emailInput}
                    onChange={(e) => setEmailInput(e.target.value)}
                    placeholder="name@domain.com"
                    className="mt-1 block w-full rounded-xl border border-[#D9E8F5] px-3 py-2 text-sm text-[#102344] placeholder:text-[#63748B]/70 focus:border-[#0B3D91] focus:outline-none focus:ring-2 focus:ring-[#3BA7F2]/30"
                    required
                  />
                </div>
                {error ? (
                  <div
                    role="alert"
                    className="rounded-xl border border-[#DC4545]/30 bg-[#DC4545]/10 px-3 py-2 text-xs text-[#DC4545]"
                  >
                    {error}
                  </div>
                ) : null}
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#0B3D91] px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-[#093277] disabled:opacity-60"
                >
                  <Mail className="h-4 w-4" />
                  <span>{submitting ? "Sending code..." : "Send Email OTP"}</span>
                </button>
              </form>
            ) : null}

            {method === "password" ? (
              <form onSubmit={(e) => void handlePasswordSubmit(e)} className="mt-4 space-y-4">
                <div>
                  <label
                    htmlFor="identifier"
                    className="block text-xs font-medium text-[#102344]"
                  >
                    Email or Phone Identifier
                  </label>
                  <input
                    id="identifier"
                    name="identifier"
                    type="text"
                    autoComplete="username"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    placeholder="analyst@artha.example"
                    className="mt-1 block w-full rounded-xl border border-[#D9E8F5] px-3 py-2 text-sm text-[#102344] placeholder:text-[#63748B]/70 focus:border-[#0B3D91] focus:outline-none focus:ring-2 focus:ring-[#3BA7F2]/30"
                    required
                  />
                </div>

                <div>
                  <label
                    htmlFor="password"
                    className="block text-xs font-medium text-[#102344]"
                  >
                    Password
                  </label>
                  <input
                    id="password"
                    name="password"
                    type="password"
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="mt-1 block w-full rounded-xl border border-[#D9E8F5] px-3 py-2 text-sm text-[#102344] focus:border-[#0B3D91] focus:outline-none focus:ring-2 focus:ring-[#3BA7F2]/30"
                    required
                  />
                </div>

                {error ? (
                  <div
                    role="alert"
                    className="rounded-xl border border-[#DC4545]/30 bg-[#DC4545]/10 px-3 py-2 text-xs text-[#DC4545]"
                  >
                    {error}
                  </div>
                ) : null}

                <button
                  type="submit"
                  disabled={submitting}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#0B3D91] px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-[#093277] disabled:opacity-60"
                >
                  <Lock className="h-4 w-4" />
                  <span>{submitting ? "Signing in..." : "Sign in"}</span>
                </button>
              </form>
            ) : null}
          </>
        )}

        <div className="mt-6 flex items-start gap-2 rounded-xl border border-[#D9E8F5] bg-[#E8F6FF]/50 px-3 py-2.5 text-[11px] text-[#63748B]">
          <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#16A879]" />
          <span>
            Protected by ARTHA GUARD (Argon2id, OIDC PKCE, HMAC-SHA256 OTP &amp; HS256
            JWT). Tokens are kept strictly in memory and never stored in browser
            storage.
          </span>
        </div>
      </div>
    </div>
  );
}
