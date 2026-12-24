"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { apiRequest, registerAuthHandlers } from "@/lib/api";

export interface UserProfile {
  id: string;
  email: string | null;
  phone: string | null;
  display_name: string | null;
  role: string;
  status: string;
  email_verified?: boolean;
  phone_verified?: boolean;
  onboarding_completed_at?: string | null;
  terms_accepted_version?: string | null;
  terms_accepted_at?: string | null;
  preferences?: Record<string, unknown>;
  created_at: string;
}

export type LoginOutcome =
  | { mfaRequired: false }
  | {
      mfaRequired: true;
      mfaChallengeToken: string;
      availableMethods: string[];
      expiresIn: number;
    };

interface JwtDisplayClaims {
  amr: string[];
  mfaVerified: boolean;
  mfaLevel: string;
  mfaEnrollmentRequired: boolean;
}

function decodeJwtDisplayClaims(token: string | null): JwtDisplayClaims {
  if (!token) {
    return { amr: [], mfaVerified: false, mfaLevel: "none", mfaEnrollmentRequired: false };
  }
  try {
    const parts = token.split(".");
    if (parts.length < 2) {
      return { amr: [], mfaVerified: false, mfaLevel: "none", mfaEnrollmentRequired: false };
    }
    const b64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const json = JSON.parse(atob(b64)) as Record<string, unknown>;
    return {
      amr: Array.isArray(json.amr) ? json.amr.map(String) : [],
      mfaVerified: json.mfa_verified === true,
      mfaLevel: typeof json.mfa_level === "string" ? json.mfa_level : "none",
      mfaEnrollmentRequired: json.mfa_enrollment_required === true,
    };
  } catch {
    return { amr: [], mfaVerified: false, mfaLevel: "none", mfaEnrollmentRequired: false };
  }
}

interface AuthContextValue {
  user: UserProfile | null;
  accessToken: string | null;
  isAuthenticated: boolean;
  isRestoring: boolean;
  sessionExpired: boolean;
  amr: string[];
  mfaVerified: boolean;
  mfaLevel: string;
  mfaEnrollmentRequired: boolean;
  login: (identifier: string, password: string) => Promise<LoginOutcome>;
  completeMfaLogin: (
    mfaChallengeToken: string,
    factor: { totpCode?: string; recoveryCode?: string }
  ) => Promise<UserProfile>;
  completeTokenLogin: (accessToken: string, refreshToken?: string | null) => Promise<UserProfile>;
  refreshProfile: () => Promise<UserProfile | null>;
  logout: () => Promise<void>;
  handleUnauthorized: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

/**
 * Holds access token strictly in React memory (never localStorage or cookies).
 */
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isRestoring, setIsRestoring] = useState<boolean>(true);
  const [sessionExpired, setSessionExpired] = useState(false);
  const refreshPromiseRef = useRef<Promise<string | null> | null>(null);
  const refreshTokenRef = useRef<string | null>(null);
  useEffect(() => {
    refreshTokenRef.current = refreshToken;
  }, [refreshToken]);

  const handleUnauthorized = useCallback(() => {
    setAccessToken(null);
    setRefreshToken(null);
    setUser(null);
    setSessionExpired(true);
  }, []);

  const refreshAccessToken = useCallback(async (): Promise<string | null> => {
    if (refreshPromiseRef.current) {
      return refreshPromiseRef.current;
    }
    const currentRefresh = refreshTokenRef.current;
    const hasCsrfCookie =
      typeof document !== "undefined" &&
      document.cookie.includes("artha_csrf_token=");
    if (!currentRefresh && !hasCsrfCookie) {
      handleUnauthorized();
      return null;
    }
    const promise = (async () => {
      try {
        const rotated = await apiRequest<{
          access_token: string;
          refresh_token?: string | null;
        }>("/auth/refresh", {
          method: "POST",
          body: currentRefresh ? { refresh_token: currentRefresh } : undefined,
        });
        setAccessToken(rotated.access_token);
        setRefreshToken(rotated.refresh_token ?? null);
        setSessionExpired(false);
        return rotated.access_token;
      } catch {
        handleUnauthorized();
        return null;
      } finally {
        refreshPromiseRef.current = null;
      }
    })();
    refreshPromiseRef.current = promise;
    return promise;
  }, [handleUnauthorized]);

  useEffect(() => {
    registerAuthHandlers(refreshAccessToken, handleUnauthorized);
    return () => registerAuthHandlers(null, null);
  }, [refreshAccessToken, handleUnauthorized]);

  // Restore browser session on page reload via HttpOnly cookie + CSRF token
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const hasCsrfCookie =
          typeof document !== "undefined" &&
          document.cookie.includes("artha_csrf_token=");
        if (!hasCsrfCookie && !refreshTokenRef.current) {
          return;
        }
        const token = await refreshAccessToken();
        if (token && !cancelled) {
          const profile = await apiRequest<UserProfile>("/users/me", { token });
          if (!cancelled) {
            setUser(profile);
            setSessionExpired(false);
          }
        }
      } catch {
        // Handled by refreshAccessToken / handleUnauthorized
      } finally {
        if (!cancelled) setIsRestoring(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshAccessToken]);

  const completeTokenLogin = useCallback(
    async (
      newAccessToken: string,
      newRefreshToken?: string | null
    ): Promise<UserProfile> => {
      setSessionExpired(false);
      const profile = await apiRequest<UserProfile>("/users/me", {
        token: newAccessToken,
      });
      setAccessToken(newAccessToken);
      setRefreshToken(newRefreshToken ?? null);
      setUser(profile);
      return profile;
    },
    []
  );

  const refreshProfile = useCallback(async (): Promise<UserProfile | null> => {
    if (!accessToken) return null;
    const profile = await apiRequest<UserProfile>("/users/me", {
      token: accessToken,
    });
    setUser(profile);
    return profile;
  }, [accessToken]);

  const login = useCallback(
    async (identifier: string, password: string): Promise<LoginOutcome> => {
      setSessionExpired(false);
      const res = await apiRequest<{
        access_token?: string;
        refresh_token?: string | null;
        mfa_required?: boolean;
        mfa_challenge_token?: string;
        available_methods?: string[];
        expires_in?: number;
      }>("/auth/login", {
        method: "POST",
        body: { identifier, password },
      });

      if (res.mfa_required && res.mfa_challenge_token) {
        return {
          mfaRequired: true,
          mfaChallengeToken: res.mfa_challenge_token,
          availableMethods: res.available_methods ?? ["totp", "recovery_code"],
          expiresIn: res.expires_in ?? 300,
        };
      }

      if (!res.access_token) {
        throw new Error("Missing access token from login response.");
      }
      await completeTokenLogin(res.access_token, res.refresh_token);
      return { mfaRequired: false };
    },
    [completeTokenLogin]
  );

  const completeMfaLogin = useCallback(
    async (
      mfaChallengeToken: string,
      factor: { totpCode?: string; recoveryCode?: string }
    ): Promise<UserProfile> => {
      const tokens = await apiRequest<{
        access_token: string;
        refresh_token?: string | null;
      }>("/auth/mfa/verify", {
        method: "POST",
        body: {
          mfa_challenge_token: mfaChallengeToken,
          ...(factor.totpCode ? { totp_code: factor.totpCode } : {}),
          ...(factor.recoveryCode ? { recovery_code: factor.recoveryCode } : {}),
        },
      });
      return completeTokenLogin(tokens.access_token, tokens.refresh_token);
    },
    [completeTokenLogin]
  );

  const logout = useCallback(async () => {
    try {
      await apiRequest("/auth/logout", {
        method: "POST",
      });
    } catch {
      // Ignore network errors on logout; clear client memory regardless.
    }
    setAccessToken(null);
    setRefreshToken(null);
    setUser(null);
    setSessionExpired(false);
  }, []);

  const jwtClaims = useMemo(() => decodeJwtDisplayClaims(accessToken), [accessToken]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      accessToken,
      isAuthenticated: Boolean(accessToken && user),
      isRestoring,
      sessionExpired,
      amr: jwtClaims.amr,
      mfaVerified: jwtClaims.mfaVerified,
      mfaLevel: jwtClaims.mfaLevel,
      mfaEnrollmentRequired: jwtClaims.mfaEnrollmentRequired,
      login,
      completeMfaLogin,
      completeTokenLogin,
      refreshProfile,
      logout,
      handleUnauthorized,
    }),
    [
      user,
      accessToken,
      isRestoring,
      sessionExpired,
      jwtClaims,
      login,
      completeMfaLogin,
      completeTokenLogin,
      refreshProfile,
      logout,
      handleUnauthorized,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
