"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, ShieldAlert } from "lucide-react";
import { ArthaLogo } from "@/components/ArthaLogo";
import { MfaChallengeStep } from "@/components/MfaChallengeStep";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";

const processedOAuthCallbacks = new Set<string>();

export default function GoogleCallbackPage() {
  const { completeTokenLogin, completeMfaLogin } = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [mfaStep, setMfaStep] = useState<{
    token: string;
    methods: string[];
  } | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    const oauthError = params.get("error");

    if (oauthError) {
      queueMicrotask(() => setError("Google sign-in was cancelled or denied."));
      return;
    }
    if (!code || !state) {
      queueMicrotask(() =>
        setError("Missing Google authorization code or state parameter.")
      );
      return;
    }

    const callbackKey = `${state}:${code}`;
    if (processedOAuthCallbacks.has(callbackKey)) {
      return;
    }
    processedOAuthCallbacks.add(callbackKey);

    const redirectUri = `${window.location.origin}/auth/google/callback`;
    apiRequest<{
      access_token?: string;
      refresh_token?: string;
      mfa_required?: boolean;
      mfa_challenge_token?: string;
      available_methods?: string[];
    }>("/auth/google/callback", {
      method: "POST",
      body: { code, state, redirect_uri: redirectUri },
    })
      .then(async (res) => {
        if (res.mfa_required && res.mfa_challenge_token) {
          setMfaStep({
            token: res.mfa_challenge_token,
            methods: res.available_methods ?? ["totp", "recovery_code"],
          });
          return;
        }
        if (!res.access_token) {
          setError("Google identity verification failed.");
          return;
        }
        const profile = await completeTokenLogin(
          res.access_token,
          res.refresh_token
        );
        if (
          !profile.terms_accepted_version &&
          profile.role.toLowerCase() === "customer"
        ) {
          router.replace("/setup");
        } else {
          router.replace("/");
        }
      })
      .catch((err) => {
        if (
          err instanceof ApiError &&
          err.code === "OIDC_BROWSER_BINDING_MISSING" &&
          state.startsWith("mob_")
        ) {
          const mobileDeepLink = `in.artha.mobile://auth/google/callback?code=${encodeURIComponent(code)}&state=${encodeURIComponent(state)}`;
          window.location.replace(mobileDeepLink);
          return;
        }
        setError(
          err instanceof ApiError
            ? err.message
            : "Google identity verification failed."
        );
      });
  }, [completeTokenLogin, router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--artha-bg-primary)] px-4 text-[var(--artha-navy)]">
      <div className="w-full max-w-md rounded-3xl border border-[var(--artha-border)] bg-[var(--artha-surface)] p-8 shadow-[var(--artha-shadow-card)]">
        <div className="flex justify-center">
          <ArthaLogo variant="horizontal" size="sm" theme="light" />
        </div>
        {mfaStep ? (
          <div className="mt-6">
            <MfaChallengeStep
              variant="light"
              availableMethods={mfaStep.methods}
              onVerify={async (factor) => {
                const profile = await completeMfaLogin(mfaStep.token, factor);
                if (
                  !profile.terms_accepted_version &&
                  profile.role.toLowerCase() === "customer"
                ) {
                  router.replace("/setup");
                } else {
                  router.replace("/");
                }
              }}
              onCancel={() => router.replace("/login")}
            />
          </div>
        ) : error ? (
          <div className="mt-6 space-y-4 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[var(--artha-critical-bg)] text-[var(--artha-critical)]">
              <ShieldAlert className="h-6 w-6" />
            </div>
            <p className="text-sm font-semibold text-[var(--artha-navy)]">
              Sign-In Failed
            </p>
            <p className="text-xs text-[var(--artha-text-muted)]">{error}</p>
            <Link
              href="/login"
              className="inline-block rounded-xl bg-[var(--artha-accent)] px-4 py-2 text-xs font-semibold text-white hover:bg-[var(--artha-accent-hover)]"
            >
              Return to Sign In
            </Link>
          </div>
        ) : (
          <div className="mt-6 flex flex-col items-center gap-3 text-center">
            <Loader2 className="h-7 w-7 animate-spin text-[var(--artha-accent)]" />
            <p className="text-sm font-medium text-[var(--artha-navy)]">
              Verifying Google OIDC identity...
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
