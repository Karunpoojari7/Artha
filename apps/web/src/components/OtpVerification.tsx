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
  const isDark = variant === "dark";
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
        <div className="flex h-16 w-16 items-center justify-center rounded-full bg-[#16A879]/15 text-[#16A879]">
          <CheckCircle2 className="h-9 w-9" />
        </div>
        <h2
          className={`font-display mt-4 text-xl font-bold ${
            isDark ? "text-[#F4F7FC]" : "text-[#102344]"
          }`}
        >
          Identity Verified
        </h2>
        <p className={`mt-1 text-xs ${isDark ? "text-[#A9B8CC]" : "text-[#63748B]"}`}>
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
        className={`inline-flex items-center gap-1.5 text-xs font-medium ${
          isDark
            ? "text-[#A9B8CC] hover:text-[#F4F7FC]"
            : "text-[#63748B] hover:text-[#0B3D91]"
        }`}
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        <span>Change {channel === "phone" ? "mobile number" : "email"}</span>
      </button>

      <div>
        <h2
          className={`font-display text-xl font-bold ${
            isDark ? "text-[#F4F7FC]" : "text-[#102344]"
          }`}
        >
          Verify {channel === "phone" ? "Mobile Number" : "Email Address"}
        </h2>
        <p className={`mt-1 text-xs ${isDark ? "text-[#A9B8CC]" : "text-[#63748B]"}`}>
          Enter the 6-digit single-use verification code sent to{" "}
          <strong className={isDark ? "text-[#F4F7FC]" : "text-[#102344]"}>
            {maskedTarget}
          </strong>
          .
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
            className={
              isDark
                ? "h-12 w-full rounded-xl border border-[#405777] bg-[#172B48] text-center text-lg font-semibold tabular-nums text-[#F4F7FC] focus:border-[#3882F6] focus:outline-none focus:ring-2 focus:ring-[#3882F6]/30"
                : "h-12 w-full rounded-xl border border-[#D9E8F5] bg-[#E8F6FF]/40 text-center text-lg font-semibold tabular-nums text-[#102344] focus:border-[#0B3D91] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#3BA7F2]/30"
            }
          />
        ))}
      </div>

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
        type="button"
        disabled={verifying || combined.length !== 6}
        onClick={() => void submitCode(combined)}
        className={
          isDark
            ? "flex w-full items-center justify-center gap-2 rounded-xl bg-[#FF2E4D] px-4 py-3 text-sm font-semibold text-white shadow-[0_10px_25px_-6px_rgba(255,46,77,0.5)] hover:bg-[#E02441] disabled:cursor-not-allowed disabled:opacity-55"
            : "flex w-full items-center justify-center gap-2 rounded-xl bg-[#0B3D91] px-4 py-3 text-sm font-semibold text-white shadow-sm hover:bg-[#093277] disabled:cursor-not-allowed disabled:opacity-55"
        }
      >
        {verifying ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : (
          <ShieldCheck className="h-4 w-4" />
        )}
        <span>{verifying ? "Verifying..." : "Verify & Continue"}</span>
      </button>

      <div
        className={`flex items-center justify-between text-xs ${
          isDark ? "text-[#A9B8CC]" : "text-[#63748B]"
        }`}
      >
        <span>Code expires in {Math.max(1, Math.round(expiresInSeconds / 60))} minutes</span>
        <button
          type="button"
          disabled={secondsLeft > 0 || resending}
          onClick={() => void handleResend()}
          className={`inline-flex items-center gap-1 font-semibold ${
            isDark
              ? "text-[#F4F7FC] disabled:cursor-not-allowed disabled:text-[#A9B8CC]/60"
              : "text-[#0B3D91] disabled:cursor-not-allowed disabled:text-[#63748B]"
          }`}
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
