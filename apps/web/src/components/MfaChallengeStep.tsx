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
  const isDark = variant === "dark";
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
      <div
        className={
          isDark
            ? "flex items-start gap-3 rounded-xl border border-[#405777] bg-[#172B48] p-3"
            : "flex items-start gap-3 rounded-xl border border-[#D9E8F5] bg-[#E8F6FF]/70 p-3"
        }
      >
        <ShieldCheck
          className={`mt-0.5 h-5 w-5 shrink-0 ${isDark ? "text-[#3882F6]" : "text-[#0B3D91]"}`}
        />
        <div>
          <p className={`text-sm font-semibold ${isDark ? "text-[#F4F7FC]" : "text-[#102344]"}`}>
            Two-Step Verification Required
          </p>
          <p className={`mt-0.5 text-xs ${isDark ? "text-[#A9B8CC]" : "text-[#63748B]"}`}>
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
            className={`block text-xs font-semibold ${isDark ? "text-[#F4F7FC]" : "text-[#102344]"}`}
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
            className={
              isDark
                ? "mt-1 w-full rounded-xl border border-[#405777] bg-[#172B48] px-3 py-2.5 font-mono text-sm uppercase tracking-wider text-[#F4F7FC] placeholder-[#A9B8CC]/50 focus:border-[#3882F6] focus:outline-none"
                : "mt-1 w-full rounded-xl border border-[#D9E8F5] bg-white px-3 py-2.5 font-mono text-sm uppercase tracking-wider text-[#102344] focus:border-[#3BA7F2] focus:outline-none"
            }
          />
        </div>
      ) : (
        <div>
          <label
            htmlFor="mfa-totp-input"
            className={`block text-xs font-semibold ${isDark ? "text-[#F4F7FC]" : "text-[#102344]"}`}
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
            className={
              isDark
                ? "mt-1 w-full rounded-xl border border-[#405777] bg-[#172B48] px-3 py-2.5 text-center font-mono text-lg font-bold tracking-[0.35em] text-[#F4F7FC] placeholder-[#A9B8CC]/50 focus:border-[#3882F6] focus:outline-none"
                : "mt-1 w-full rounded-xl border border-[#D9E8F5] bg-white px-3 py-2.5 text-center font-mono text-lg font-bold tracking-[0.35em] text-[#102344] focus:border-[#3BA7F2] focus:outline-none"
            }
          />
        </div>
      )}

      {error ? (
        <div
          role="alert"
          className={
            isDark
              ? "rounded-xl border border-[#FF2E4D]/40 bg-[#FF2E4D]/10 px-3 py-2 text-xs text-[#FF8FA0]"
              : "rounded-xl border border-[#DC4545]/30 bg-[#DC4545]/10 px-3 py-2 text-xs text-[#DC4545]"
          }
        >
          {error}
        </div>
      ) : null}

      <button
        type="submit"
        disabled={submitting}
        className={
          isDark
            ? "flex w-full items-center justify-center gap-2 rounded-xl bg-[#FF2E4D] px-4 py-2.5 text-sm font-semibold text-white shadow-[0_10px_25px_-6px_rgba(255,46,77,0.5)] transition hover:bg-[#E02441] disabled:opacity-55"
            : "flex w-full items-center justify-center gap-2 rounded-xl bg-[#0B3D91] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#093277] disabled:opacity-55"
        }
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
            className={`font-semibold hover:underline ${
              isDark ? "text-[#F4F7FC]" : "text-[#0B3D91]"
            }`}
          >
            {useRecovery ? "Use authenticator code" : "Use a recovery code"}
          </button>
        ) : (
          <span />
        )}
        <button
          type="button"
          onClick={onCancel}
          className={`font-medium ${
            isDark ? "text-[#A9B8CC] hover:text-[#F4F7FC]" : "text-[#63748B] hover:text-[#102344]"
          }`}
        >
          Back to sign in
        </button>
      </div>
    </form>
  );
}
