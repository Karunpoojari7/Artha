"use client";

import React, { useEffect, useState } from "react";
import {
  ArrowLeft,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Mail,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { mapAuthErrorMessage } from "@/lib/auth-errors";

type ResetStage = "request" | "confirm" | "done";

export function ForgotPasswordFlow({
  initialEmail = "",
  onBackToLogin,
}: {
  initialEmail?: string;
  onBackToLogin: (prefillEmail?: string) => void;
}) {
  const [stage, setStage] = useState<ResetStage>("request");
  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [expiresSeconds, setExpiresSeconds] = useState(300);
  const [submitting, setSubmitting] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setTimeout(() => setCooldown((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  const hasMinLength = newPassword.length >= 10;
  const hasUpper = /[A-Z]/.test(newPassword);
  const hasLower = /[a-z]/.test(newPassword);
  const hasDigitOrSymbol = /[\d\W_]/.test(newPassword);
  const passwordsMatch = newPassword.length > 0 && newPassword === confirmPassword;

  const handleRequestReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);

    const trimmed = email.trim().toLowerCase();
    if (!trimmed || !trimmed.includes("@")) {
      setError("Please enter a valid registered email address.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await apiRequest<{
        cooldown_seconds?: number;
        expires_in_seconds?: number;
      }>("/auth/password-reset/request", {
        method: "POST",
        body: { email: trimmed },
      });
      setEmail(trimmed);
      setCooldown(res.cooldown_seconds ?? 45);
      setExpiresSeconds(res.expires_in_seconds ?? 300);
      setNotice("If an account exists for this email, a 6-digit reset code has been sent.");
      setStage("confirm");
    } catch (err) {
      setError(mapAuthErrorMessage(err, "reset"));
    } finally {
      setSubmitting(false);
    }
  };

  const handleResend = async () => {
    if (cooldown > 0 || resending) return;
    setError(null);
    setNotice(null);
    setResending(true);
    try {
      const res = await apiRequest<{
        cooldown_seconds?: number;
        expires_in_seconds?: number;
      }>("/auth/password-reset/request", {
        method: "POST",
        body: { email: email.trim().toLowerCase() },
      });
      setCooldown(res.cooldown_seconds ?? 45);
      setExpiresSeconds(res.expires_in_seconds ?? 300);
      setNotice("A new 6-digit reset code has been sent if the account exists.");
    } catch (err) {
      setError(mapAuthErrorMessage(err, "reset"));
    } finally {
      setResending(false);
    }
  };

  const handleConfirmReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setNotice(null);

    const cleanCode = code.replace(/\D/g, "");
    if (!/^\d{6}$/.test(cleanCode)) {
      setError("Enter the 6-digit verification code sent to your email.");
      return;
    }
    if (!hasMinLength || !hasUpper || !hasLower || !hasDigitOrSymbol) {
      setError("Password must be at least 10 characters with upper, lower, and number/symbol.");
      return;
    }
    if (!passwordsMatch) {
      setError("New password and confirmation do not match.");
      return;
    }

    setSubmitting(true);
    try {
      await apiRequest<{ status: string; message: string }>("/auth/password-reset/confirm", {
        method: "POST",
        body: {
          email: email.trim().toLowerCase(),
          code: cleanCode,
          new_password: newPassword,
        },
      });
      setCode("");
      setNewPassword("");
      setConfirmPassword("");
      setStage("done");
    } catch (err) {
      setError(mapAuthErrorMessage(err, "reset"));
    } finally {
      setSubmitting(false);
    }
  };

  if (stage === "done") {
    return (
      <div className="space-y-5 py-4 text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-[var(--artha-success-bg)] text-[var(--artha-success)]">
          <CheckCircle2 className="h-8 w-8" />
        </div>
        <div>
          <h2 className="font-display text-xl font-bold text-[var(--artha-navy)]">
            Password Updated
          </h2>
          <p className="mt-1.5 text-xs text-[var(--artha-text-muted)]">
            Your password has been reset and previous active sessions were revoked. Sign in with your new password.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onBackToLogin(email)}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--artha-accent)] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[var(--artha-accent-hover)]"
        >
          <ShieldCheck className="h-4 w-4" />
          <span>Return to Sign In</span>
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={() => onBackToLogin()}
        className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--artha-slate-blue)] transition hover:text-[var(--artha-accent)]"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        <span>Back to sign in</span>
      </button>

      <div>
        <h2 className="font-display text-xl font-bold text-[var(--artha-navy)]">
          {stage === "request" ? "Reset Your Password" : "Verify OTP & Set Password"}
        </h2>
        <p className="mt-1 text-xs text-[var(--artha-text-muted)]">
          {stage === "request"
            ? "Enter your registered email address to receive a 6-digit password-reset code."
            : `Enter the 6-digit code sent to ${email} and choose a strong new password.`}
        </p>
      </div>

      {notice ? (
        <div className="rounded-xl border border-[var(--artha-info-border)] bg-[var(--artha-info-bg)] px-3 py-2 text-xs text-[var(--artha-navy)]">
          {notice}
        </div>
      ) : null}

      {stage === "request" ? (
        <form onSubmit={(e) => void handleRequestReset(e)} className="space-y-4">
          <div>
            <label htmlFor="reset-email" className="block text-xs font-semibold text-[var(--artha-navy)]">
              Registered Email Address
            </label>
            <div className="relative mt-1.5">
              <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-[var(--artha-slate-blue)]" />
              <input
                id="reset-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@domain.com"
                className="w-full rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] py-2.5 pl-9 pr-3 text-sm text-[var(--artha-navy)] placeholder-[#64748B]/70 focus:border-[var(--artha-accent)] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20"
              />
            </div>
          </div>

          {error ? (
            <div
              role="alert"
              className="rounded-xl border border-[var(--artha-critical-border)] bg-[var(--artha-critical-bg)] px-3 py-2 text-xs text-[#9E262E]"
            >
              {error}
            </div>
          ) : null}

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--artha-accent)] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[var(--artha-accent-hover)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Mail className="h-4 w-4" />
            )}
            <span>{submitting ? "Sending Reset Code..." : "Send Reset OTP"}</span>
          </button>
        </form>
      ) : (
        <form onSubmit={(e) => void handleConfirmReset(e)} className="space-y-3.5">
          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="reset-otp" className="block text-xs font-semibold text-[var(--artha-navy)]">
                6-Digit Reset OTP
              </label>
              <span className="text-[11px] text-[var(--artha-text-muted)]">
                Expires in {Math.ceil(expiresSeconds / 60)} min
              </span>
            </div>
            <input
              id="reset-otp"
              type="text"
              inputMode="numeric"
              maxLength={6}
              autoComplete="one-time-code"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
              placeholder="000000"
              className="mt-1.5 w-full rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] px-3 py-2.5 text-center font-mono text-base font-bold tracking-[0.35em] text-[var(--artha-navy)] placeholder-[#64748B]/50 focus:border-[var(--artha-accent)] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20"
            />
          </div>

          <div>
            <label htmlFor="reset-new-password" className="block text-xs font-semibold text-[var(--artha-navy)]">
              New Password
            </label>
            <div className="relative mt-1.5">
              <input
                id="reset-new-password"
                type={showNewPassword ? "text" : "password"}
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="At least 10 characters"
                className="w-full rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] py-2.5 pl-3 pr-10 text-sm text-[var(--artha-navy)] placeholder-[#64748B]/70 focus:border-[var(--artha-accent)] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20"
              />
              <button
                type="button"
                aria-label={showNewPassword ? "Hide new password" : "Show new password"}
                onClick={() => setShowNewPassword((v) => !v)}
                className="absolute right-2.5 top-2.5 text-[var(--artha-text-muted)] hover:text-[var(--artha-navy)]"
              >
                {showNewPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div>
            <label
              htmlFor="reset-confirm-password"
              className="block text-xs font-semibold text-[var(--artha-navy)]"
            >
              Confirm New Password
            </label>
            <div className="relative mt-1.5">
              <input
                id="reset-confirm-password"
                type={showConfirmPassword ? "text" : "password"}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter new password"
                className="w-full rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] py-2.5 pl-3 pr-10 text-sm text-[var(--artha-navy)] placeholder-[#64748B]/70 focus:border-[var(--artha-accent)] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20"
              />
              <button
                type="button"
                aria-label={
                  showConfirmPassword ? "Hide confirm password" : "Show confirm password"
                }
                onClick={() => setShowConfirmPassword((v) => !v)}
                className="absolute right-2.5 top-2.5 text-[var(--artha-text-muted)] hover:text-[var(--artha-navy)]"
              >
                {showConfirmPassword ? (
                  <EyeOff className="h-4 w-4" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-1.5 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] p-2.5 text-[11px]">
            <span className={hasMinLength ? "font-medium text-[var(--artha-success)]" : "text-[var(--artha-text-muted)]"}>
              {hasMinLength ? "✓" : "•"} 10+ characters
            </span>
            <span className={hasUpper && hasLower ? "font-medium text-[var(--artha-success)]" : "text-[var(--artha-text-muted)]"}>
              {hasUpper && hasLower ? "✓" : "•"} Upper &amp; lowercase
            </span>
            <span className={hasDigitOrSymbol ? "font-medium text-[var(--artha-success)]" : "text-[var(--artha-text-muted)]"}>
              {hasDigitOrSymbol ? "✓" : "•"} Number or symbol
            </span>
            <span className={passwordsMatch ? "font-medium text-[var(--artha-success)]" : "text-[var(--artha-text-muted)]"}>
              {passwordsMatch ? "✓" : "•"} Passwords match
            </span>
          </div>

          {error ? (
            <div
              role="alert"
              className="rounded-xl border border-[var(--artha-critical-border)] bg-[var(--artha-critical-bg)] px-3 py-2 text-xs text-[#9E262E]"
            >
              {error}
            </div>
          ) : null}

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--artha-accent)] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[var(--artha-accent-hover)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <KeyRound className="h-4 w-4" />
            )}
            <span>{submitting ? "Updating Password..." : "Reset Password"}</span>
          </button>

          <div className="flex items-center justify-between text-xs text-[var(--artha-text-muted)]">
            <button
              type="button"
              onClick={() => {
                setStage("request");
                setError(null);
              }}
              className="hover:text-[var(--artha-navy)]"
            >
              Change email
            </button>
            <button
              type="button"
              disabled={cooldown > 0 || resending}
              onClick={() => void handleResend()}
              className="inline-flex items-center gap-1 font-semibold text-[var(--artha-accent)] disabled:cursor-not-allowed disabled:text-[var(--artha-text-muted)]"
            >
              <RefreshCw className={`h-3 w-3 ${resending ? "animate-spin" : ""}`} />
              <span>{cooldown > 0 ? `Resend in ${cooldown}s` : "Resend OTP"}</span>
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
