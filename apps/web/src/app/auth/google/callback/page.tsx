"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, ShieldAlert } from "lucide-react";
import { ArthaLogo } from "@/components/ArthaLogo";
import { MfaChallengeStep } from "@/components/MfaChallengeStep";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";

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
        setError(
          err instanceof ApiError
            ? err.message
            : "Google identity verification failed."
        );
      });
  }, [completeTokenLogin, router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#0B1A33] px-4 text-[#F4F7FC]">
      <div className="w-full max-w-md rounded-3xl border border-[#405777] bg-[#132645]/90 p-8 shadow-2xl backdrop-blur-xl">
        <div className="flex justify-center">
          <ArthaLogo variant="horizontal" size="sm" theme="dark" />
        </div>
        {mfaStep ? (
          <div className="mt-6">
            <MfaChallengeStep
              variant="dark"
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
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[#DC4545]/10 text-[#DC4545]">
              <ShieldAlert className="h-6 w-6" />
            </div>
            <p className="text-sm font-semibold text-[#102344]">
              Sign-In Failed
            </p>
            <p className="text-xs text-[#63748B]">{error}</p>
            <Link
              href="/login"
              className="inline-block rounded-xl bg-[#0B3D91] px-4 py-2 text-xs font-semibold text-white hover:bg-[#093277]"
            >
              Return to Sign In
            </Link>
          </div>
        ) : (
          <div className="mt-6 flex flex-col items-center gap-3 text-center">
            <Loader2 className="h-7 w-7 animate-spin text-[#0B3D91]" />
            <p className="text-sm font-medium text-[#102344]">
              Verifying Google OIDC identity...
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
