"use client";

import React, { useState } from "react";
import { KeyRound, ShieldCheck } from "lucide-react";
import { mapAuthErrorMessage } from "@/lib/auth-errors";

export function MfaChallengeStep({
  availableMethods,
  variant = "light",
  onVerify,
  onCancel,
}: {
  availableMethods: string[];
  variant?: "light" | "dark";
  onVerify: (factor: { totpCode?: string; recoveryCode?: string }) => Promise<void>;
  onCancel: () => void;
}) {
  void variant;
  const [useRecovery, setUseRecovery] = useState(false);
  const [totpCode, setTotpCode] = useState("");
  const [recoveryCode, setRecoveryCode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const supportsRecovery = availableMethods.includes("recovery_code");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);

    if (useRecovery) {
      if (recoveryCode.trim().length < 8) {
        setError("Enter a valid recovery code.");
        return;
      }
    } else if (!/^\d{6}$/.test(totpCode.trim())) {
      setError("Enter the 6-digit code from your authenticator app.");
      return;
    }

    setSubmitting(true);
    try {
      await onVerify(
        useRecovery
          ? { recoveryCode: recoveryCode.trim() }
          : { totpCode: totpCode.trim() }
      );
    } catch (err) {
      setError(mapAuthErrorMessage(err, "mfa"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
      <div className="flex items-start gap-3 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-primary)] p-3">
        <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[var(--artha-accent)]" />
        <div>
          <p className="text-sm font-semibold text-[var(--artha-navy)]">
            Two-Step Verification Required
          </p>
          <p className="mt-0.5 text-xs text-[var(--artha-text-muted)]">
            {useRecovery
              ? "Enter one of your single-use recovery codes to complete sign-in."
              : "Enter the 6-digit code from your authenticator app."}
          </p>
        </div>
      </div>

      {useRecovery ? (
        <div>
          <label
            htmlFor="mfa-recovery-input"
            className="block text-xs font-semibold text-[var(--artha-navy)]"
          >
            Recovery Code
          </label>
          <input
            id="mfa-recovery-input"
            type="text"
            value={recoveryCode}
            onChange={(e) => setRecoveryCode(e.target.value)}
            placeholder="XXXX-XXXX-XXXX"
            autoComplete="one-time-code"
            className="mt-1.5 w-full rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] px-3 py-2.5 font-mono text-sm uppercase tracking-wider text-[var(--artha-navy)] placeholder-[#64748B]/60 focus:border-[var(--artha-accent)] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20"
          />
        </div>
      ) : (
        <div>
          <label
            htmlFor="mfa-totp-input"
            className="block text-xs font-semibold text-[var(--artha-navy)]"
          >
            6-Digit Authenticator Code
          </label>
          <input
            id="mfa-totp-input"
            type="text"
            inputMode="numeric"
            maxLength={6}
            value={totpCode}
            onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
            placeholder="000000"
            autoComplete="one-time-code"
            className="mt-1.5 w-full rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] px-3 py-2.5 text-center font-mono text-lg font-bold tracking-[0.35em] text-[var(--artha-navy)] placeholder-[#64748B]/60 focus:border-[var(--artha-accent)] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20"
          />
        </div>
      )}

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
        className="flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--artha-accent)] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[var(--artha-accent-hover)] disabled:opacity-55"
      >
        <KeyRound className="h-4 w-4" />
        <span>{submitting ? "Verifying..." : "Verify & Continue"}</span>
      </button>

      <div className="flex items-center justify-between text-xs">
        {supportsRecovery ? (
          <button
            type="button"
            onClick={() => {
              setUseRecovery((v) => !v);
              setError(null);
            }}
            className="font-semibold text-[var(--artha-accent)] hover:underline"
          >
            {useRecovery ? "Use authenticator code" : "Use a recovery code"}
          </button>
        ) : (
          <span />
        )}
        <button
          type="button"
          onClick={onCancel}
          className="font-medium text-[var(--artha-text-muted)] hover:text-[var(--artha-navy)]"
        >
          Back to sign in
        </button>
      </div>
    </form>
  );
}
