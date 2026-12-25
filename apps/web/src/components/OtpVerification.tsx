"use client";

import React, { useEffect, useRef, useState } from "react";
import { ArrowLeft, CheckCircle2, Loader2, RefreshCw, ShieldCheck } from "lucide-react";
import { mapAuthErrorMessage } from "@/lib/auth-errors";

export function OtpVerification({
  channel,
  maskedTarget,
  cooldownSeconds = 45,
  expiresInSeconds = 300,
  variant = "light",
  onVerify,
  onResend,
  onBack,
}: {
  channel: "email" | "phone";
  maskedTarget: string;
  cooldownSeconds?: number;
  expiresInSeconds?: number;
  variant?: "light" | "dark";
  onVerify: (code: string) => Promise<void>;
  onResend: () => Promise<void>;
  onBack: () => void;
}) {
  void variant;
  const [digits, setDigits] = useState<string[]>(["", "", "", "", "", ""]);
  const [secondsLeft, setSecondsLeft] = useState(cooldownSeconds);
  const [verifying, setVerifying] = useState(false);
  const [resending, setResending] = useState(false);
  const [verified, setVerified] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRefs = useRef<Array<HTMLInputElement | null>>([]);

  useEffect(() => {
    inputRefs.current[0]?.focus();
  }, []);

  useEffect(() => {
    if (secondsLeft <= 0) return;
    const timer = window.setTimeout(() => setSecondsLeft((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [secondsLeft]);

  const submitCode = async (code: string) => {
    setError(null);
    if (!/^\d{6}$/.test(code)) {
      setError("Enter all 6 numeric digits of your verification code.");
      return;
    }
    setVerifying(true);
    try {
      await onVerify(code);
      setVerified(true);
    } catch (err) {
      setError(mapAuthErrorMessage(err, "otp"));
    } finally {
      setVerifying(false);
    }
  };

  const handleDigitChange = (idx: number, raw: string) => {
    const clean = raw.replace(/\D/g, "");
    if (!clean) {
      const next = [...digits];
      next[idx] = "";
      setDigits(next);
      return;
    }
    if (clean.length > 1) {
      const chars = clean.slice(0, 6).split("");
      const next = ["", "", "", "", "", ""];
      chars.forEach((c, i) => {
        next[i] = c;
      });
      setDigits(next);
      const focusIdx = Math.min(chars.length, 5);
      inputRefs.current[focusIdx]?.focus();
      if (chars.length === 6) {
        void submitCode(next.join(""));
      }
      return;
    }
    const next = [...digits];
    next[idx] = clean;
    setDigits(next);
    if (idx < 5) {
      inputRefs.current[idx + 1]?.focus();
    }
  };

  const handleKeyDown = (idx: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Backspace" && !digits[idx] && idx > 0) {
      inputRefs.current[idx - 1]?.focus();
    }
  };

  const handlePaste = (e: React.ClipboardEvent<HTMLInputElement>) => {
    const pasted = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6);
    if (!pasted) return;
    e.preventDefault();
    const next = ["", "", "", "", "", ""];
    pasted.split("").forEach((c, i) => {
      next[i] = c;
    });
    setDigits(next);
    inputRefs.current[Math.min(pasted.length - 1, 5)]?.focus();
    if (pasted.length === 6) {
      void submitCode(next.join(""));
    }
  };

  const handleResend = async () => {
    if (secondsLeft > 0 || resending) return;
    setError(null);
    setResending(true);
    try {
      await onResend();
      setSecondsLeft(cooldownSeconds);
      setDigits(["", "", "", "", "", ""]);
      inputRefs.current[0]?.focus();
    } catch (err) {
      setError(mapAuthErrorMessage(err, channel));
    } finally {
      setResending(false);
    }
  };

  if (verified) {
    return (
      <div className="flex flex-col items-center py-8 text-center">
        <div className="flex h-16 w-16 items-center justify-center rounded-full bg-[var(--artha-success-bg)] text-[var(--artha-success)]">
          <CheckCircle2 className="h-9 w-9" />
        </div>
        <h2 className="font-display mt-4 text-xl font-bold text-[var(--artha-navy)]">
          Identity Verified
        </h2>
        <p className="mt-1 text-xs text-[var(--artha-text-muted)]">
          Establishing your encrypted ARTHA session...
        </p>
      </div>
    );
  }

  const combined = digits.join("");

  return (
    <div className="space-y-5">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--artha-slate-blue)] hover:text-[var(--artha-accent)]"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        <span>Change {channel === "phone" ? "mobile number" : "email"}</span>
      </button>

      <div>
        <h2 className="font-display text-xl font-bold text-[var(--artha-navy)]">
          Verify {channel === "phone" ? "Mobile Number" : "Email Address"}
        </h2>
        <p className="mt-1 text-xs text-[var(--artha-text-muted)]">
          Enter the 6-digit single-use verification code sent to{" "}
          <strong className="text-[var(--artha-navy)]">{maskedTarget}</strong>.
        </p>
      </div>

      <div
        className="grid grid-cols-6 gap-2"
        role="group"
        aria-label="6-digit OTP input"
      >
        {digits.map((d, idx) => (
          <input
            key={idx}
            ref={(el) => {
              inputRefs.current[idx] = el;
            }}
            type="text"
            inputMode="numeric"
            autoComplete={idx === 0 ? "one-time-code" : "off"}
            maxLength={6}
            aria-label={`OTP digit ${idx + 1}`}
            value={d}
            onChange={(e) => handleDigitChange(idx, e.target.value)}
            onKeyDown={(e) => handleKeyDown(idx, e)}
            onPaste={handlePaste}
            className="h-12 w-full rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-supporting)] text-center text-lg font-semibold tabular-nums text-[var(--artha-navy)] focus:border-[var(--artha-accent)] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20"
          />
        ))}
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
        type="button"
        disabled={verifying || combined.length !== 6}
        onClick={() => void submitCode(combined)}
        className="flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--artha-accent)] px-4 py-3 text-sm font-semibold text-white shadow-xs hover:bg-[var(--artha-accent-hover)] disabled:cursor-not-allowed disabled:opacity-55"
      >
        {verifying ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : (
          <ShieldCheck className="h-4 w-4" />
        )}
        <span>{verifying ? "Verifying..." : "Verify & Continue"}</span>
      </button>

      <div className="flex items-center justify-between text-xs text-[var(--artha-text-muted)]">
        <span>Code expires in {Math.max(1, Math.round(expiresInSeconds / 60))} minutes</span>
        <button
          type="button"
          disabled={secondsLeft > 0 || resending}
          onClick={() => void handleResend()}
          className="inline-flex items-center gap-1 font-semibold text-[var(--artha-accent)] disabled:cursor-not-allowed disabled:text-[var(--artha-text-muted)]"
        >
          <RefreshCw className={`h-3 w-3 ${resending ? "animate-spin" : ""}`} />
          <span>
            {secondsLeft > 0 ? `Resend in ${secondsLeft}s` : "Resend Code"}
          </span>
        </button>
      </div>
    </div>
  );
}
