"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Lock, ShieldCheck } from "lucide-react";
import { ArthaLogo } from "@/components/ArthaLogo";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";

export default function AccountSetupPage() {
  const { user, accessToken, isAuthenticated, refreshProfile } = useAuth();
  const router = useRouter();

  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [securityAlerts, setSecurityAlerts] = useState(true);
  const [biometricPref, setBiometricPref] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [completed, setCompleted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isAuthenticated) {
      router.replace("/login");
    }
  }, [isAuthenticated, router]);

  if (!isAuthenticated || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#E8F6FF] text-sm text-[#63748B]">
        Verifying ARTHA session...
      </div>
    );
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setError(null);
    if (!displayName.trim()) {
      setError("Please enter your display name.");
      return;
    }
    if (!acceptTerms) {
      setError("Please accept the ARTHA Privacy Policy and Terms of Service.");
      return;
    }
    setSubmitting(true);
    try {
      await apiRequest("/auth/setup", {
        method: "POST",
        token: accessToken,
        body: {
          display_name: displayName.trim(),
          accept_terms: acceptTerms,
          terms_version: "2026-v1",
          security_alerts_enabled: securityAlerts,
          biometric_unlock_preferred: biometricPref,
        },
      });
      await refreshProfile();
      setCompleted(true);
      window.setTimeout(() => {
        router.replace("/");
      }, 900);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Unable to save account setup."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="flex min-h-screen items-center justify-center px-4 py-8"
      style={{
        background:
          "linear-gradient(160deg, #E8F6FF 0%, #F8FAFC 55%, #E6FCF7 100%)",
      }}
    >
      <div className="w-full max-w-lg rounded-3xl border border-[#D9E8F5] bg-white p-8 shadow-lg">
        <ArthaLogo variant="horizontal" size="sm" />

        {completed ? (
          <div className="py-10 text-center">
            <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-[#16A879]/15 text-[#16A879]">
              <CheckCircle2 className="h-9 w-9" />
            </div>
            <h1 className="font-display mt-4 text-2xl font-bold text-[#102344]">
              Account Ready
            </h1>
            <p className="mt-1.5 text-sm text-[#63748B]">
              Your ARTHA security profile and consent preferences are confirmed.
              Redirecting to your dashboard...
            </p>
          </div>
        ) : (
          <>
            <div className="mt-6">
              <h1 className="font-display text-2xl font-bold text-[#102344]">
                Complete Your ARTHA Profile
              </h1>
              <p className="mt-1 text-xs text-[#63748B]">
                Only essential profile details are requested. We never collect bank
                passwords during onboarding.
              </p>
            </div>

            <div className="mt-4 flex items-center justify-between rounded-xl border border-[#D9E8F5] bg-[#E8F6FF]/60 px-3.5 py-2.5 text-xs">
              <div>
                <span className="block text-[11px] text-[#63748B]">
                  Authenticated Identity
                </span>
                <strong className="text-[#102344]">
                  {user.email || user.phone || user.id}
                </strong>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-[#16A879]/15 px-2.5 py-0.5 text-[11px] font-semibold text-[#16A879]">
                <ShieldCheck className="h-3.5 w-3.5" />
                Verified
              </span>
            </div>

            <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4">
              <div>
                <label
                  htmlFor="setup-display-name"
                  className="block text-xs font-medium text-[#102344]"
                >
                  Full Name or Display Name
                </label>
                <input
                  id="setup-display-name"
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Karun Poojari"
                  className="mt-1 block w-full rounded-xl border border-[#D9E8F5] px-3 py-2 text-sm text-[#102344] focus:border-[#0B3D91] focus:outline-none focus:ring-2 focus:ring-[#3BA7F2]/30"
                  required
                />
              </div>

              <div className="space-y-2.5 rounded-xl border border-[#D9E8F5] bg-slate-50/70 p-3.5 text-xs">
                <p className="font-semibold text-[#102344]">
                  Security Preferences
                </p>
                <label className="flex items-center justify-between gap-2 text-[#102344]">
                  <span>Enable suspicious activity alerts</span>
                  <input
                    type="checkbox"
                    checked={securityAlerts}
                    onChange={(e) => setSecurityAlerts(e.target.checked)}
                    className="h-4 w-4 accent-[#0B3D91]"
                  />
                </label>
                <label className="flex items-center justify-between gap-2 text-[#102344]">
                  <span>Prefer device biometric unlock (mobile)</span>
                  <input
                    type="checkbox"
                    checked={biometricPref}
                    onChange={(e) => setBiometricPref(e.target.checked)}
                    className="h-4 w-4 accent-[#0B3D91]"
                  />
                </label>
              </div>

              <label className="flex items-start gap-2.5 text-xs text-[#63748B]">
                <input
                  type="checkbox"
                  checked={acceptTerms}
                  onChange={(e) => setAcceptTerms(e.target.checked)}
                  className="mt-0.5 h-4 w-4 accent-[#0B3D91]"
                />
                <span>
                  I accept the ARTHA Privacy Notice and Terms of Service (version{" "}
                  <code className="text-[#102344]">2026-v1</code>). Consent timestamp
                  is recorded for auditability.
                </span>
              </label>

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
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#0B3D91] px-4 py-3 text-sm font-semibold text-white shadow-sm hover:bg-[#093277] disabled:opacity-60"
              >
                <Lock className="h-4 w-4" />
                <span>
                  {submitting ? "Saving profile..." : "Finish Setup & Open Dashboard"}
                </span>
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
