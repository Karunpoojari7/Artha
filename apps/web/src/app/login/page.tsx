"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ChevronRight,
  Crosshair,
  Eye,
  EyeOff,
  Fingerprint,
  GitBranch,
  Lock,
  Mail,
  Search,
  ShieldCheck,
  Sparkles,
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

export default function LoginPage() {
  const { login, completeMfaLogin, completeTokenLogin, sessionExpired } = useAuth();
  const router = useRouter();

  const [method, setMethod] = useState<AuthMethod>("password");
  const [email, setEmail] = useState("");
  const [otpEmail, setOtpEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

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
    <div className="relative min-h-screen overflow-x-hidden bg-[#081A2F] text-[#F4F7FC]">
      {/* Local Optimized Digital Globe & Financial Network Backdrop (Desktop/Tablet) */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 hidden bg-cover bg-center bg-no-repeat opacity-95 md:block"
        style={{ backgroundImage: "url('/images/artha-network-globe.svg')" }}
      />

      {/* Top Bar */}
      <header className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between px-5 pt-6 sm:px-6">
        <ArthaLogo variant="horizontal" size="sm" theme="dark" />
        <div className="flex items-center gap-2.5">
          <div className="hidden items-center gap-1.5 rounded-full border border-[#2E4A70] bg-[#132B46]/85 px-3 py-1 text-[11px] font-medium text-[#A9B8CC] sm:inline-flex">
            <ShieldCheck className="h-3.5 w-3.5 text-[#16C7A7]" />
            <span>
              Secured by <strong className="text-[#FF2E4D]">ARTHA GUARD</strong>
            </span>
          </div>
          <Link
            href="/welcome"
            className="inline-flex items-center gap-1.5 rounded-full border border-[#2E4A70] bg-[#132B46]/85 px-3 py-1 text-xs font-semibold text-[#F4F7FC] transition hover:border-[#3882F6] hover:bg-[#1E3A5F]"
          >
            <Sparkles className="h-3.5 w-3.5 text-[#3882F6]" />
            <span>Tour</span>
          </Link>
        </div>
      </header>

      <main className="relative z-10 mx-auto grid w-full max-w-6xl grid-cols-1 items-center gap-8 px-5 py-7 sm:px-6 lg:grid-cols-12 lg:gap-10 lg:py-10">
        {/* Left Editorial Section (60/30/10 hierarchy, simplified on tablet, hidden on small mobile) */}
        <section className="hidden space-y-6 md:block lg:col-span-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-[#FF2E4D]/55 bg-[#132B46]/85 px-4 py-1.5 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#F4F7FC] shadow-[0_0_20px_-6px_rgba(255,46,77,0.4)]">
            <Crosshair className="h-3.5 w-3.5 text-[#FF2E4D]" />
            <span>Financial Crime Intelligence</span>
          </div>

          <div className="space-y-3">
            <h1 className="font-display text-4xl font-extrabold leading-[1.06] tracking-tight text-[#F4F7FC] lg:text-[52px]">
              Detect. Trace.
              <br />
              <span className="text-[#FF2E4D]">Disrupt.</span>
            </h1>
            <p className="max-w-md text-sm leading-relaxed text-[#A9B8CC] lg:text-[15px]">
              A unified intelligence platform to investigate financial fraud, trace multi-hop
              money trails, and proactively disrupt financial crime.
            </p>
          </div>

          <div className="hidden max-w-lg grid-cols-2 gap-3.5 lg:grid">
            {[
              {
                icon: ShieldCheck,
                title: "MFA & Passkeys",
                desc: "Phishing-resistant WebAuthn & TOTP enforcement.",
              },
              {
                icon: Activity,
                title: "Fraud Investigation",
                desc: "Real-time fraud scoring and case triage.",
              },
              {
                icon: GitBranch,
                title: "Money-Trail Analysis",
                desc: "Multi-hop mule and entity graph tracing.",
              },
              {
                icon: Search,
                title: "Threat Intelligence",
                desc: "Verified IOC and provider enrichment.",
              },
            ].map((item) => (
              <div
                key={item.title}
                className="flex items-start gap-3 rounded-2xl border border-[#2E4A70] bg-[#132B46]/78 p-3.5 backdrop-blur-sm"
              >
                <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#FF2E4D]/35 bg-[#183354]">
                  <item.icon className="h-4 w-4 text-[#FF2E4D]" />
                </div>
                <div className="min-w-0">
                  <p className="text-[13px] font-semibold text-[#F4F7FC]">{item.title}</p>
                  <p className="mt-0.5 text-[11px] leading-snug text-[#A9B8CC]">{item.desc}</p>
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 pt-2 text-xs text-[#A9B8CC]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-[#16C7A7]" />
              Platform security and audit trails
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-[#3882F6]" />
              Real-time intelligence
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-[#FF2E4D]" />
              Enterprise-grade protection
            </span>
          </div>
        </section>

        {/* Right Authentication Panel */}
        <section className="mx-auto w-full max-w-[448px] lg:col-span-6 lg:ml-auto">
          <div className="relative overflow-hidden rounded-3xl border border-[#2E4A70] bg-[#132B46]/88 p-7 shadow-[0_28px_70px_-15px_rgba(3,10,24,0.9),0_0_40px_-18px_rgba(255,46,77,0.35)] backdrop-blur-md sm:p-8">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -left-16 -top-16 h-44 w-44 rounded-full bg-[#FF2E4D]/18 blur-2xl"
            />
            <div className="relative mb-6 text-center">
              <div className="mb-3 flex items-center justify-center gap-2.5">
                <ArthaLogo variant="mark" size="sm" theme="dark" />
                <span className="font-display text-lg font-extrabold tracking-[0.18em] text-[#F4F7FC]">
                  ARTHA
                </span>
              </div>
              <h2 className="font-display text-[26px] font-bold tracking-tight text-[#F4F7FC]">
                Welcome to ARTHA
              </h2>
              <p className="mt-1 text-xs text-[#A9B8CC]">
                Your Money. Your Intelligence. Sign in to continue.
              </p>
            </div>

            {sessionExpired ? (
              <div
                role="status"
                className="mb-4 rounded-xl border border-[#F5B942]/40 bg-[#F5B942]/10 px-3.5 py-2.5 text-xs text-[#F5B942]"
              >
                Your session expired or was revoked. Please sign in again.
              </div>
            ) : null}

            {mfaStep ? (
              <MfaChallengeStep
                variant="dark"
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
            ) : forgotPasswordMode ? (
              <ForgotPasswordFlow
                initialEmail={email}
                onBackToLogin={(prefill) => {
                  setForgotPasswordMode(false);
                  setError(null);
                  if (prefill) {
                    setEmail(prefill);
                    setMethod("password");
                  }
                }}
              />
            ) : otpStep ? (
              <OtpVerification
                variant="dark"
                channel="email"
                maskedTarget={otpStep.masked}
                cooldownSeconds={otpStep.cooldown}
                expiresInSeconds={otpStep.expiresIn}
                onBack={() => {
                  setOtpStep(null);
                  setError(null);
                }}
                onResend={async () => {
                  const res = await apiRequest<{
                    cooldown_seconds?: number;
                    expires_in_seconds?: number;
                  }>("/auth/otp/email/request", {
                    method: "POST",
                    body: { email: otpStep.target, purpose: "login" },
                  });
                  setOtpStep({
                    ...otpStep,
                    cooldown: res.cooldown_seconds ?? 45,
                    expiresIn: res.expires_in_seconds ?? 300,
                  });
                }}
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
              />
            ) : (
              <>
                {/* 1. Primary Passwordless: Passkey & Google */}
                <div className="space-y-2.5">
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void handlePasskeySignIn()}
                    className="group flex w-full items-center justify-between rounded-xl border border-[#405777] bg-[#172B48] px-4 py-3 text-sm font-semibold text-[#F4F7FC] transition hover:border-[#FF2E4D]/70 hover:bg-[#1E3A5F] disabled:opacity-55"
                  >
                    <span className="flex items-center gap-2.5">
                      <Fingerprint className="h-4 w-4 text-[#FF2E4D]" />
                      <span>Sign in with Passkey</span>
                    </span>
                    <ChevronRight className="h-4 w-4 text-[#A9B8CC] transition group-hover:translate-x-0.5 group-hover:text-[#F4F7FC]" />
                  </button>

                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void handleGoogleSignIn()}
                    className="group flex w-full items-center justify-between rounded-xl border border-[#405777] bg-[#172B48] px-4 py-3 text-sm font-semibold text-[#F4F7FC] transition hover:border-[#3882F6]/70 hover:bg-[#1E3A5F] disabled:opacity-55"
                  >
                    <span className="flex items-center gap-2.5">
                      <span className="flex h-4 w-4 items-center justify-center rounded-full bg-white text-[11px] font-bold text-[#0B1A33]">
                        G
                      </span>
                      <span>Continue with Google</span>
                    </span>
                    <ChevronRight className="h-4 w-4 text-[#A9B8CC] transition group-hover:translate-x-0.5 group-hover:text-[#F4F7FC]" />
                  </button>
                </div>

                <div className="my-5 flex items-center gap-3">
                  <div className="h-px flex-1 bg-[#405777]/70" />
                  <span className="text-[11px] font-medium uppercase tracking-wider text-[#A9B8CC]">
                    or sign in with email
                  </span>
                  <div className="h-px flex-1 bg-[#405777]/70" />
                </div>

                {/* 2. Email & Password / Email OTP Tabs (Mobile login removed) */}
                <div
                  className="grid grid-cols-2 rounded-xl border border-[#405777] bg-[#0B1A33]/75 p-1"
                  role="tablist"
                  aria-label="Email authentication method"
                >
                  {[
                    { id: "password", label: "Email & Password", icon: Lock },
                    { id: "email", label: "Email OTP", icon: Mail },
                  ].map((tab) => {
                    const active = method === tab.id;
                    const Icon = tab.icon;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        onClick={() => {
                          setMethod(tab.id as AuthMethod);
                          setError(null);
                        }}
                        className={`flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition ${
                          active
                            ? "bg-[#FF2E4D] text-white shadow-sm"
                            : "text-[#A9B8CC] hover:text-[#F4F7FC]"
                        }`}
                      >
                        <Icon className="h-3.5 w-3.5" />
                        <span>{tab.label}</span>
                      </button>
                    );
                  })}
                </div>

                {method === "password" ? (
                  <form
                    onSubmit={(e) => void handlePasswordSubmit(e)}
                    className="mt-5 space-y-4"
                  >
                    <div>
                      <label
                        htmlFor="login-email"
                        className="block text-xs font-medium text-[#F4F7FC]"
                      >
                        Email Address
                      </label>
                      <div className="relative mt-1.5">
                        <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-[#A9B8CC]" />
                        <input
                          id="login-email"
                          type="email"
                          autoComplete="username"
                          value={email}
                          onChange={(e) => setEmail(e.target.value)}
                          placeholder="you@domain.com"
                          className="w-full rounded-xl border border-[#405777] bg-[#172B48] py-2.5 pl-9 pr-3 text-sm text-[#F4F7FC] placeholder-[#A9B8CC]/60 focus:border-[#3882F6] focus:outline-none focus:ring-2 focus:ring-[#3882F6]/30"
                        />
                      </div>
                    </div>

                    <div>
                      <div className="flex items-center justify-between">
                        <label
                          htmlFor="login-password"
                          className="block text-xs font-medium text-[#F4F7FC]"
                        >
                          Password
                        </label>
                        <button
                          type="button"
                          onClick={() => {
                            setForgotPasswordMode(true);
                            setError(null);
                          }}
                          className="text-xs font-medium text-[#FF2E4D] hover:underline"
                        >
                          Forgot password?
                        </button>
                      </div>
                      <div className="relative mt-1.5">
                        <Lock className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-[#A9B8CC]" />
                        <input
                          id="login-password"
                          type={showPassword ? "text" : "password"}
                          autoComplete="current-password"
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          placeholder="Enter your password"
                          className="w-full rounded-xl border border-[#405777] bg-[#172B48] py-2.5 pl-9 pr-10 text-sm text-[#F4F7FC] placeholder-[#A9B8CC]/60 focus:border-[#3882F6] focus:outline-none focus:ring-2 focus:ring-[#3882F6]/30"
                        />
                        <button
                          type="button"
                          aria-label={showPassword ? "Hide password" : "Show password"}
                          onClick={() => setShowPassword((v) => !v)}
                          className="absolute right-2.5 top-2.5 text-[#A9B8CC] hover:text-[#F4F7FC]"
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
                          htmlFor="login-recovery-code"
                          className="block text-xs font-medium text-[#F4F7FC]"
                        >
                          Single-Use Recovery Code
                        </label>
                        <input
                          id="login-recovery-code"
                          type="text"
                          value={recoveryCode}
                          onChange={(e) => setRecoveryCode(e.target.value)}
                          placeholder="XXXX-XXXX-XXXX"
                          className="mt-1.5 w-full rounded-xl border border-[#405777] bg-[#172B48] px-3 py-2.5 font-mono text-sm uppercase tracking-wider text-[#F4F7FC] placeholder-[#A9B8CC]/50 focus:border-[#3882F6] focus:outline-none"
                        />
                      </div>
                    ) : null}

                    {error ? (
                      <div
                        role="alert"
                        className="rounded-xl border border-[#FF2E4D]/40 bg-[#FF2E4D]/10 px-3 py-2 text-xs text-[#FF8FA0]"
                      >
                        {error}
                      </div>
                    ) : null}

                    <button
                      type="submit"
                      disabled={submitting}
                      className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#FF2E4D] px-4 py-3 text-sm font-semibold text-white shadow-[0_12px_28px_-8px_rgba(255,46,77,0.55)] transition hover:bg-[#E02441] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      <span>
                        {submitting
                          ? recoveryMode
                            ? "Recovering Account..."
                            : "Signing in..."
                          : recoveryMode
                            ? "Recover Account & Revoke Lost Passkeys"
                            : "Sign in to ARTHA"}
                      </span>
                      <ChevronRight className="h-4 w-4" />
                    </button>

                    <div className="text-center">
                      <button
                        type="button"
                        onClick={() => {
                          setRecoveryMode((v) => !v);
                          setError(null);
                        }}
                        className="text-xs font-medium text-[#A9B8CC] transition hover:text-[#F4F7FC] hover:underline"
                      >
                        {recoveryMode
                          ? "Back to standard sign-in"
                          : "Lost your passkey? Use recovery code"}
                      </button>
                    </div>
                  </form>
                ) : (
                  <form onSubmit={(e) => void requestEmailOtp(e)} className="mt-5 space-y-4">
                    <div>
                      <label
                        htmlFor="otp-email"
                        className="block text-xs font-medium text-[#F4F7FC]"
                      >
                        Email Address
                      </label>
                      <div className="relative mt-1.5">
                        <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-[#A9B8CC]" />
                        <input
                          id="otp-email"
                          type="email"
                          autoComplete="username"
                          value={otpEmail}
                          onChange={(e) => setOtpEmail(e.target.value)}
                          placeholder="you@domain.com"
                          className="w-full rounded-xl border border-[#405777] bg-[#172B48] py-2.5 pl-9 pr-3 text-sm text-[#F4F7FC] placeholder-[#A9B8CC]/60 focus:border-[#3882F6] focus:outline-none focus:ring-2 focus:ring-[#3882F6]/30"
                        />
                      </div>
                    </div>

                    {error ? (
                      <div
                        role="alert"
                        className="rounded-xl border border-[#FF2E4D]/40 bg-[#FF2E4D]/10 px-3 py-2 text-xs text-[#FF8FA0]"
                      >
                        {error}
                      </div>
                    ) : null}

                    <button
                      type="submit"
                      disabled={submitting}
                      className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#FF2E4D] px-4 py-3 text-sm font-semibold text-white shadow-[0_12px_28px_-8px_rgba(255,46,77,0.55)] transition hover:bg-[#E02441] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      <Mail className="h-4 w-4" />
                      <span>{submitting ? "Sending Code..." : "Send Email OTP"}</span>
                    </button>
                  </form>
                )}
              </>
            )}

            <div className="mt-6 rounded-xl border border-[#405777]/60 bg-[#0B1A33]/65 px-3.5 py-2.5 text-[11px] leading-relaxed text-[#A9B8CC]">
              Protected by <strong className="text-[#F4F7FC]">ARTHA GUARD</strong> (Argon2id,
              WebAuthn, OIDC PKCE, HMAC-SHA256 OTP &amp; HS256 JWT). Access tokens are kept
              strictly in memory.
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
