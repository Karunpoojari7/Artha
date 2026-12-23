"use client";

import React, { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { TextInput } from "@/components/ui/Input";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";

export default function SettingsPage() {
  const { user, accessToken, logout } = useAuth();
  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setSaving(true);
    setStatusMessage(null);
    setErrorMessage(null);
    try {
      await apiRequest("/users/me", {
        method: "PATCH",
        token: accessToken,
        body: { display_name: displayName.trim() || null },
      });
      setStatusMessage("Profile display name updated.");
    } catch (err) {
      setErrorMessage(
        err instanceof ApiError ? err.message : "Unable to update profile."
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell title="Settings & Security Posture" breadcrumb="Settings">
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Analyst Profile"
            subtitle="Manage your authenticated ARTHA GUARD profile"
          />
          <CardBody>
            <form onSubmit={(e) => void handleSave(e)} className="space-y-4">
              <TextInput
                id="settings-email"
                label="Account Identifier"
                value={user?.email || user?.phone || ""}
                disabled
              />
              <TextInput
                id="settings-role"
                label="Assigned Role (Server-Enforced)"
                value={(user?.role || "").toUpperCase()}
                disabled
              />
              <TextInput
                id="settings-display-name"
                label="Display Name"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Enter analyst display name"
              />
              {statusMessage ? (
                <p className="text-xs font-medium text-emerald-700">
                  {statusMessage}
                </p>
              ) : null}
              {errorMessage ? (
                <p className="text-xs font-medium text-red-700">
                  {errorMessage}
                </p>
              ) : null}
              <Button type="submit" loading={saving}>
                Save Profile
              </Button>
            </form>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Session & Security Controls"
            subtitle="Active ARTHA GUARD browser protections"
          />
          <CardBody className="space-y-3 text-xs text-slate-600">
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <p className="font-semibold text-slate-900">In-Memory Access Token</p>
              <p className="mt-1">
                Access tokens are kept strictly in React memory and are never
                written to <code>localStorage</code> or <code>sessionStorage</code>.
              </p>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <p className="font-semibold text-slate-900">
                Single-Use Rotating Refresh Tokens
              </p>
              <p className="mt-1">
                Refresh tokens rotate on every use with server-side reuse
                detection. Signing out revokes the active session.
              </p>
            </div>
            <Button variant="secondary" onClick={() => void logout()}>
              Revoke Session & Sign Out
            </Button>
          </CardBody>
        </Card>
      </div>
    </AppShell>
  );
}
