"use client";

import React, { createContext, useCallback, useContext, useMemo, useState } from "react";
import { apiRequest } from "@/lib/api";

export interface UserProfile {
  id: string;
  email: string | null;
  phone: string | null;
  display_name: string | null;
  role: string;
  status: string;
  created_at: string;
}

interface AuthContextValue {
  user: UserProfile | null;
  accessToken: string | null;
  isAuthenticated: boolean;
  sessionExpired: boolean;
  login: (identifier: string, password: string) => Promise<void>;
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
  const [sessionExpired, setSessionExpired] = useState(false);

  const handleUnauthorized = useCallback(() => {
    setAccessToken(null);
    setRefreshToken(null);
    setUser(null);
    setSessionExpired(true);
  }, []);

  const login = useCallback(async (identifier: string, password: string) => {
    setSessionExpired(false);
    const tokens = await apiRequest<{
      access_token: string;
      refresh_token: string;
    }>("/auth/login", {
      method: "POST",
      body: { identifier, password },
    });

    const profile = await apiRequest<UserProfile>("/users/me", {
      token: tokens.access_token,
    });

    setAccessToken(tokens.access_token);
    setRefreshToken(tokens.refresh_token);
    setUser(profile);
  }, []);

  const logout = useCallback(async () => {
    if (refreshToken) {
      try {
        await apiRequest("/auth/logout", {
          method: "POST",
          body: { refresh_token: refreshToken },
        });
      } catch {
        // Ignore network errors on logout; clear client memory regardless.
      }
    }
    setAccessToken(null);
    setRefreshToken(null);
    setUser(null);
    setSessionExpired(false);
  }, [refreshToken]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      accessToken,
      isAuthenticated: Boolean(accessToken && user),
      sessionExpired,
      login,
      logout,
      handleUnauthorized,
    }),
    [user, accessToken, sessionExpired, login, logout, handleUnauthorized]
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
