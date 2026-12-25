"use client";

import React, { useCallback, useEffect, useState } from "react";
import QRCode from "qrcode";
import {
  Check,
  Copy,
  Fingerprint,
  KeyRound,
  Pencil,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Smartphone,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { TextInput } from "@/components/ui/Input";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";
import { mapAuthErrorMessage } from "@/lib/auth-errors";
import { formatTimestamp } from "@/lib/format";
import {
  isWebAuthnSupported,
  mapWebAuthnBrowserError,
  prepareRegistrationOptions,
  serializeRegistrationCredential,
} from "@/lib/webauthn";

interface PasskeyItem {
  id: string;
  credential_id: string;
  device_name: string;
  transports: string[];
  sign_count: number;
  backup_eligible: boolean;
  backup_state: boolean;
  last_used_at: string | null;
  created_at: string;
}

interface TotpStatus {
  enabled: boolean;
  verified_at: string | null;
  created_at: string | null;
}

interface TotpEnrollData {
  manual_entry_key: string;
  provisioning_uri: string;
  issuer: string;
  account_name: string;
  qr_data_url: string;
}

interface RecoveryStatus {
  remaining_count: number;
  batch_id: string | null;
  created_at: string | null;
}

export default function SettingsPage() {
  const {
    user,
    accessToken,
    mfaVerified,
    mfaLevel,
    mfaEnrollmentRequired,
    amr,
    logout,
  } = useAuth();

  // Profile state
  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [profileStatus, setProfileStatus] = useState<string | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);

  // Passkey state
  const [passkeys, setPasskeys] = useState<PasskeyItem[]>([]);
  const [newDeviceName, setNewDeviceName] = useState("");
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [passkeyBusy, setPasskeyBusy] = useState(false);
  const [passkeyMsg, setPasskeyMsg] = useState<string | null>(null);
  const [passkeyErr, setPasskeyErr] = useState<string | null>(null);

  // TOTP state
  const [totpStatus, setTotpStatus] = useState<TotpStatus | null>(null);
  const [totpEnroll, setTotpEnroll] = useState<TotpEnrollData | null>(null);
  const [totpConfirmCode, setTotpConfirmCode] = useState("");
  const [totpReauthPassword, setTotpReauthPassword] = useState("");
  const [totpReauthCode, setTotpReauthCode] = useState("");
  const [showTotpManage, setShowTotpManage] = useState<"disable" | "reset" | null>(
    null
  );
  const [totpBusy, setTotpBusy] = useState(false);
  const [totpMsg, setTotpMsg] = useState<string | null>(null);
  const [totpErr, setTotpErr] = useState<string | null>(null);

  // Recovery codes state (never persisted in browser storage)
  const [recoveryStatus, setRecoveryStatus] = useState<RecoveryStatus | null>(
    null
  );
  const [generatedCodes, setGeneratedCodes] = useState<string[] | null>(null);
  const [copiedCodes, setCopiedCodes] = useState(false);
  const [regenPassword, setRegenPassword] = useState("");
  const [regenTotp, setRegenTotp] = useState("");
  const [showRegenForm, setShowRegenForm] = useState(false);
  const [recoveryBusy, setRecoveryBusy] = useState(false);
  const [recoveryMsg, setRecoveryMsg] = useState<string | null>(null);
  const [recoveryErr, setRecoveryErr] = useState<string | null>(null);

  const loadSecurityState = useCallback(async () => {
    if (!accessToken) return;
    try {
      const [pkList, totpSt, recSt] = await Promise.all([
        apiRequest<PasskeyItem[]>("/auth/passkeys", { token: accessToken }),
        apiRequest<TotpStatus>("/auth/totp/status", { token: accessToken }),
        apiRequest<RecoveryStatus>("/auth/recovery/codes/status", {
          token: accessToken,
        }),
      ]);
      setPasskeys(pkList);
      setTotpStatus(totpSt);
      setRecoveryStatus(recSt);
    } catch {
      // Non-blocking initial load; individual actions report errors explicitly
    }
  }, [accessToken]);

  useEffect(() => {
    if (!accessToken) return;
    let cancelled = false;
    Promise.all([
      apiRequest<PasskeyItem[]>("/auth/passkeys", { token: accessToken }),
      apiRequest<TotpStatus>("/auth/totp/status", { token: accessToken }),
      apiRequest<RecoveryStatus>("/auth/recovery/codes/status", {
        token: accessToken,
      }),
    ])
      .then(([pkList, totpSt, recSt]) => {
        if (cancelled) return;
        setPasskeys(pkList);
        setTotpStatus(totpSt);
        setRecoveryStatus(recSt);
      })
      .catch(() => {
        // Non-blocking initial load; individual actions report errors explicitly
      });
    return () => {
      cancelled = true;
    };
  }, [accessToken]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setSavingProfile(true);
    setProfileStatus(null);
    setProfileError(null);
    try {
      await apiRequest("/users/me", {
        method: "PATCH",
        token: accessToken,
        body: { display_name: displayName.trim() || null },
      });
      setProfileStatus("Profile display name updated.");
    } catch (err) {
      setProfileError(
        err instanceof ApiError ? err.message : "Unable to update profile."
      );
    } finally {
      setSavingProfile(false);
    }
  };

  // --- Passkey Handlers ---
  const handleRegisterPasskey = async () => {
    if (!accessToken) return;
    setPasskeyErr(null);
    setPasskeyMsg(null);
    if (!isWebAuthnSupported()) {
      setPasskeyErr("Passkeys are not supported in this browser or device.");
      return;
    }
    setPasskeyBusy(true);
    try {
      const optRes = await apiRequest<{
        challenge_id: string;
        options: Record<string, unknown>;
      }>("/auth/passkeys/register/options", {
        method: "POST",
        token: accessToken,
      });
      const publicKey = prepareRegistrationOptions(optRes.options);
      const cred = (await navigator.credentials.create({
        publicKey,
      })) as PublicKeyCredential | null;

      if (!cred) {
        setPasskeyErr("Passkey registration was cancelled.");
        return;
      }

      const serialized = serializeRegistrationCredential(cred);
      await apiRequest<PasskeyItem>("/auth/passkeys/register/verify", {
        method: "POST",
        token: accessToken,
        body: {
          challenge_id: optRes.challenge_id,
          credential: serialized,
          device_name: newDeviceName.trim() || "Browser Passkey",
        },
      });
      setNewDeviceName("");
      setPasskeyMsg("Passkey registered successfully.");
      await loadSecurityState();
    } catch (err) {
      if (err instanceof DOMException) {
        setPasskeyErr(mapWebAuthnBrowserError(err));
      } else {
        setPasskeyErr(mapAuthErrorMessage(err, "passkey"));
      }
    } finally {
      setPasskeyBusy(false);
    }
  };

  const handleRenamePasskey = async (id: string) => {
    if (!accessToken || !renameValue.trim()) return;
    setPasskeyBusy(true);
    setPasskeyErr(null);
    try {
      await apiRequest(`/auth/passkeys/${id}`, {
        method: "PATCH",
        token: accessToken,
        body: { device_name: renameValue.trim() },
      });
      setRenamingId(null);
      setRenameValue("");
      setPasskeyMsg("Passkey renamed.");
      await loadSecurityState();
    } catch (err) {
      setPasskeyErr(mapAuthErrorMessage(err, "passkey"));
    } finally {
      setPasskeyBusy(false);
    }
  };

  const handleRevokePasskey = async (item: PasskeyItem) => {
    if (!accessToken) return;
    const isLastFactor = passkeys.length <= 1 && !totpStatus?.enabled;
    const promptMsg = isLastFactor
      ? `Warning: "${item.device_name}" is your last enrolled MFA factor. Revoke it anyway?`
      : `Revoke passkey "${item.device_name}"? It can no longer sign in.`;
    if (!window.confirm(promptMsg)) return;

    setPasskeyBusy(true);
    setPasskeyErr(null);
    setPasskeyMsg(null);
    try {
      await apiRequest(`/auth/passkeys/${item.id}`, {
        method: "DELETE",
        token: accessToken,
      });
      setPasskeyMsg(`Passkey "${item.device_name}" revoked.`);
      await loadSecurityState();
    } catch (err) {
      setPasskeyErr(mapAuthErrorMessage(err, "passkey"));
    } finally {
      setPasskeyBusy(false);
    }
  };

  // --- TOTP Handlers ---
  const handleStartTotp = async () => {
    if (!accessToken) return;
    setTotpBusy(true);
    setTotpErr(null);
    setTotpMsg(null);
    try {
      const res = await apiRequest<{
        manual_entry_key: string;
        provisioning_uri: string;
        issuer: string;
        account_name: string;
      }>("/auth/totp/enroll/start", {
        method: "POST",
        token: accessToken,
      });
      const qrDataUrl = await QRCode.toDataURL(res.provisioning_uri, {
        width: 196,
        margin: 1,
      });
      setTotpEnroll({ ...res, qr_data_url: qrDataUrl });
      setTotpConfirmCode("");
    } catch (err) {
      setTotpErr(mapAuthErrorMessage(err, "mfa"));
    } finally {
      setTotpBusy(false);
    }
  };

  const handleConfirmTotp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !/^\d{6}$/.test(totpConfirmCode.trim())) {
      setTotpErr("Enter the 6-digit code from your authenticator app.");
      return;
    }
    setTotpBusy(true);
    setTotpErr(null);
    try {
      await apiRequest("/auth/totp/enroll/confirm", {
        method: "POST",
        token: accessToken,
        body: { code: totpConfirmCode.trim() },
      });
      setTotpEnroll(null);
      setTotpConfirmCode("");
      setTotpMsg("Authenticator app enabled successfully.");
      await loadSecurityState();
    } catch (err) {
      setTotpErr(mapAuthErrorMessage(err, "mfa"));
    } finally {
      setTotpBusy(false);
    }
  };

  const handleManageTotp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !showTotpManage) return;
    if (!totpReauthPassword && !totpReauthCode) {
      setTotpErr("Enter your current password or a 6-digit authenticator code.");
      return;
    }
    setTotpBusy(true);
    setTotpErr(null);
    setTotpMsg(null);
    try {
      const body = {
        ...(totpReauthPassword ? { current_password: totpReauthPassword } : {}),
        ...(totpReauthCode ? { totp_code: totpReauthCode.trim() } : {}),
      };
      if (showTotpManage === "disable") {
        await apiRequest("/auth/totp/disable", {
          method: "POST",
          token: accessToken,
          body,
        });
        setTotpMsg("Authenticator app disabled.");
      } else {
        const res = await apiRequest<{
          manual_entry_key: string;
          provisioning_uri: string;
          issuer: string;
          account_name: string;
        }>("/auth/totp/reset", {
          method: "POST",
          token: accessToken,
          body,
        });
        const qrDataUrl = await QRCode.toDataURL(res.provisioning_uri, {
          width: 196,
          margin: 1,
        });
        setTotpEnroll({ ...res, qr_data_url: qrDataUrl });
        setTotpMsg("Authenticator secret rotated. Confirm the new code below.");
      }
      setShowTotpManage(null);
      setTotpReauthPassword("");
      setTotpReauthCode("");
      await loadSecurityState();
    } catch (err) {
      setTotpErr(mapAuthErrorMessage(err, "mfa"));
    } finally {
      setTotpBusy(false);
    }
  };

  // --- Recovery Code Handlers ---
  const handleGenerateRecoveryCodes = async () => {
    if (!accessToken) return;
    setRecoveryBusy(true);
    setRecoveryErr(null);
    setRecoveryMsg(null);
    try {
      const res = await apiRequest<{ codes: string[]; count: number }>(
        "/auth/recovery/codes/generate",
        { method: "POST", token: accessToken }
      );
      setGeneratedCodes(res.codes);
      setCopiedCodes(false);
      await loadSecurityState();
    } catch (err) {
      setRecoveryErr(mapAuthErrorMessage(err, "recovery"));
    } finally {
      setRecoveryBusy(false);
    }
  };

  const handleRegenerateRecoveryCodes = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    if (!regenPassword && !regenTotp) {
      setRecoveryErr(
        "Reauthentication required: enter your current password or authenticator code."
      );
      return;
    }
    setRecoveryBusy(true);
    setRecoveryErr(null);
    setRecoveryMsg(null);
    try {
      const res = await apiRequest<{ codes: string[]; count: number }>(
        "/auth/recovery/codes/regenerate",
        {
          method: "POST",
          token: accessToken,
          body: {
            ...(regenPassword ? { current_password: regenPassword } : {}),
            ...(regenTotp ? { totp_code: regenTotp.trim() } : {}),
          },
        }
      );
      setGeneratedCodes(res.codes);
      setCopiedCodes(false);
      setShowRegenForm(false);
      setRegenPassword("");
      setRegenTotp("");
      setRecoveryMsg(
        "New recovery codes generated. All previous codes are now invalid."
      );
      await loadSecurityState();
    } catch (err) {
      setRecoveryErr(mapAuthErrorMessage(err, "recovery"));
    } finally {
      setRecoveryBusy(false);
    }
  };

  const roleLower = (user?.role ?? "customer").toLowerCase();
  const isPrivileged = roleLower === "analyst" || roleLower === "admin";

  return (
    <AppShell title="Settings & Security Posture" breadcrumb="Settings">
      <div className="space-y-6">
        {/* Top Row: Profile & Role Security Posture */}
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader
              title="Account Profile"
              subtitle="Manage your authenticated ARTHA GUARD profile"
            />
            <CardBody>
              <form
                onSubmit={(e) => void handleSaveProfile(e)}
                className="space-y-4"
              >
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
                  placeholder="Enter display name"
                />
                {profileStatus ? (
                  <p className="text-xs font-medium text-emerald-700">
                    {profileStatus}
                  </p>
                ) : null}
                {profileError ? (
                  <p className="text-xs font-medium text-red-700">
                    {profileError}
                  </p>
                ) : null}
                <Button type="submit" loading={savingProfile}>
                  Save Profile
                </Button>
              </form>
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title="Session & MFA Posture"
              subtitle="Server-verified authentication status"
            />
            <CardBody className="space-y-3 text-xs text-slate-600">
              <div className="flex items-start gap-2.5 rounded-md border border-slate-200 bg-slate-50 p-3">
                {mfaVerified ? (
                  <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                ) : (
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                )}
                <div>
                  <p className="font-semibold text-slate-900">
                    {mfaVerified
                      ? `MFA Verified (${mfaLevel.toUpperCase()})`
                      : mfaEnrollmentRequired
                        ? "Mandatory MFA Enrollment Pending"
                        : "Standard Session"}
                  </p>
                  <p className="mt-0.5">
                    Methods: {amr.length ? amr.join(", ") : "session"} · Policy:{" "}
                    {isPrivileged
                      ? "Mandatory Passkey / Authenticator MFA"
                      : "Passkey Preferred · Optional TOTP"}
                  </p>
                </div>
              </div>
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="font-semibold text-slate-900">
                  HttpOnly Refresh Cookie + CSRF
                </p>
                <p className="mt-1">
                  Access tokens stay strictly in memory; refresh tokens rotate in
                  an HttpOnly cookie protected by <code>X-CSRF-Token</code>.
                </p>
              </div>
              <Button variant="danger" onClick={() => void logout()}>
                Revoke Session &amp; Sign Out
              </Button>
            </CardBody>
          </Card>
        </div>

        {/* Section A: Passkey Management */}
        <Card>
          <CardHeader
            title="Passkeys (Primary Authentication)"
            subtitle="Sign in with platform biometrics, Face ID, Touch ID, or device PIN via WebAuthn"
          />
          <CardBody className="space-y-4">
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-[220px] flex-1">
                <TextInput
                  id="new-passkey-name"
                  label="Device / Passkey Label"
                  value={newDeviceName}
                  onChange={(e) => setNewDeviceName(e.target.value)}
                  placeholder="e.g. Work Laptop Windows Hello"
                />
              </div>
              <Button
                type="button"
                loading={passkeyBusy}
                onClick={() => void handleRegisterPasskey()}
              >
                <Fingerprint className="mr-1.5 h-4 w-4" />
                Register New Passkey
              </Button>
            </div>

            {passkeyMsg ? (
              <p className="text-xs font-medium text-emerald-700">
                {passkeyMsg}
              </p>
            ) : null}
            {passkeyErr ? (
              <p role="alert" className="text-xs font-medium text-red-700">
                {passkeyErr}
              </p>
            ) : null}

            {passkeys.length === 0 ? (
              <p className="rounded-md border border-dashed border-slate-300 p-4 text-xs text-slate-500">
                No passkeys registered yet. Register a passkey for passwordless
                MFA sign-in.
              </p>
            ) : (
              <div className="divide-y divide-slate-200 rounded-md border border-slate-200">
                {passkeys.map((pk) => (
                  <div
                    key={pk.id}
                    className="flex flex-wrap items-center justify-between gap-3 p-3 text-xs"
                  >
                    <div className="min-w-0 flex-1">
                      {renamingId === pk.id ? (
                        <div className="flex items-center gap-2">
                          <input
                            type="text"
                            value={renameValue}
                            onChange={(e) => setRenameValue(e.target.value)}
                            aria-label="New passkey name"
                            className="rounded border border-slate-300 px-2 py-1 text-xs"
                          />
                          <Button
                            type="button"
                            onClick={() => void handleRenamePasskey(pk.id)}
                          >
                            Save
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            onClick={() => setRenamingId(null)}
                          >
                            Cancel
                          </Button>
                        </div>
                      ) : (
                        <>
                          <p className="font-semibold text-slate-900">
                            {pk.device_name}
                          </p>
                          <p className="mt-0.5 text-slate-500">
                            Created {formatTimestamp(pk.created_at)}
                            {pk.last_used_at
                              ? ` · Last used ${formatTimestamp(pk.last_used_at)}`
                              : " · Never used"}
                            {pk.transports.length
                              ? ` · ${pk.transports.join(", ")}`
                              : ""}
                          </p>
                        </>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setRenamingId(pk.id);
                          setRenameValue(pk.device_name);
                        }}
                        className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Pencil className="h-3 w-3" />
                        Rename
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleRevokePasskey(pk)}
                        className="inline-flex items-center gap-1 rounded border border-red-200 px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-50"
                      >
                        <Trash2 className="h-3 w-3" />
                        Revoke
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        </Card>

        {/* Section B & C: Authenticator App (TOTP) + Recovery Codes */}
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader
              title="Authenticator App (TOTP Backup)"
              subtitle="RFC 6238 6-digit verification for Google Authenticator, Microsoft Authenticator, or 1Password"
            />
            <CardBody className="space-y-4 text-xs">
              <div className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 p-3">
                <div className="flex items-center gap-2">
                  <Smartphone className="h-4 w-4 text-[var(--artha-accent)]" />
                  <span className="font-semibold text-slate-900">
                    Status: {totpStatus?.enabled ? "Enabled" : "Not Enabled"}
                  </span>
                </div>
                {totpStatus?.enabled ? (
                  <div className="flex gap-2">
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => {
                        setShowTotpManage("reset");
                        setTotpErr(null);
                      }}
                    >
                      Rotate Key
                    </Button>
                    <Button
                      type="button"
                      variant="danger"
                      onClick={() => {
                        setShowTotpManage("disable");
                        setTotpErr(null);
                      }}
                    >
                      Disable
                    </Button>
                  </div>
                ) : !totpEnroll ? (
                  <Button
                    type="button"
                    loading={totpBusy}
                    onClick={() => void handleStartTotp()}
                  >
                    Enable Authenticator
                  </Button>
                ) : null}
              </div>

              {totpEnroll ? (
                <form
                  onSubmit={(e) => void handleConfirmTotp(e)}
                  className="space-y-3 rounded-xl border border-[var(--artha-border)] bg-[var(--artha-bg-primary)]/50 p-4"
                >
                  <p className="font-semibold text-slate-900">
                    Scan QR Code (Shown Once During Enrollment)
                  </p>
                  <div className="flex flex-col items-center gap-3 sm:flex-row">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={totpEnroll.qr_data_url}
                      alt="ARTHA Authenticator QR Code"
                      width={160}
                      height={160}
                      className="rounded-lg border border-slate-200 bg-white p-2"
                    />
                    <div className="min-w-0 flex-1 space-y-2">
                      <p className="text-slate-600">
                        Manual setup key (never shown again after confirmation):
                      </p>
                      <code className="block break-all rounded bg-white px-2.5 py-1.5 font-mono text-xs font-bold text-[var(--artha-accent)]">
                        {totpEnroll.manual_entry_key}
                      </code>
                    </div>
                  </div>
                  <TextInput
                    id="totp-confirm-code"
                    label="Enter 6-Digit Code to Confirm"
                    value={totpConfirmCode}
                    onChange={(e) =>
                      setTotpConfirmCode(e.target.value.replace(/\D/g, ""))
                    }
                    placeholder="000000"
                    maxLength={6}
                  />
                  <div className="flex gap-2">
                    <Button type="submit" loading={totpBusy}>
                      Verify &amp; Enable
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => setTotpEnroll(null)}
                    >
                      Cancel
                    </Button>
                  </div>
                </form>
              ) : null}

              {showTotpManage ? (
                <form
                  onSubmit={(e) => void handleManageTotp(e)}
                  className="space-y-3 rounded-md border border-amber-200 bg-amber-50/70 p-4"
                >
                  <p className="font-semibold text-amber-950">
                    {showTotpManage === "disable"
                      ? "Reauthenticate to Disable Authenticator"
                      : "Reauthenticate to Rotate Authenticator Secret"}
                  </p>
                  <TextInput
                    id="totp-reauth-pw"
                    type="password"
                    label="Current Password"
                    value={totpReauthPassword}
                    onChange={(e) => setTotpReauthPassword(e.target.value)}
                  />
                  <TextInput
                    id="totp-reauth-code"
                    label="Or Current 6-Digit Authenticator Code"
                    value={totpReauthCode}
                    onChange={(e) =>
                      setTotpReauthCode(e.target.value.replace(/\D/g, ""))
                    }
                    maxLength={6}
                  />
                  <div className="flex gap-2">
                    <Button type="submit" loading={totpBusy}>
                      Confirm
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => setShowTotpManage(null)}
                    >
                      Cancel
                    </Button>
                  </div>
                </form>
              ) : null}

              {totpMsg ? (
                <p className="font-medium text-emerald-700">{totpMsg}</p>
              ) : null}
              {totpErr ? (
                <p role="alert" className="font-medium text-red-700">
                  {totpErr}
                </p>
              ) : null}
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title="One-Time Recovery Codes"
              subtitle="Store offline in a password manager or printed safe; each code works once"
            />
            <CardBody className="space-y-4 text-xs">
              <div className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 p-3">
                <div className="flex items-center gap-2">
                  <KeyRound className="h-4 w-4 text-[var(--artha-accent)]" />
                  <span className="font-semibold text-slate-900">
                    Remaining Unused Codes:{" "}
                    {recoveryStatus?.remaining_count ?? 0}
                  </span>
                </div>
                {(recoveryStatus?.remaining_count ?? 0) === 0 ? (
                  <Button
                    type="button"
                    loading={recoveryBusy}
                    onClick={() => void handleGenerateRecoveryCodes()}
                  >
                    Generate Codes
                  </Button>
                ) : (
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => {
                      setShowRegenForm((v) => !v);
                      setRecoveryErr(null);
                    }}
                  >
                    <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                    Regenerate
                  </Button>
                )}
              </div>

              {showRegenForm ? (
                <form
                  onSubmit={(e) => void handleRegenerateRecoveryCodes(e)}
                  className="space-y-3 rounded-md border border-amber-200 bg-amber-50/70 p-4"
                >
                  <p className="font-semibold text-amber-950">
                    Warning: Regenerating invalidates all unused previous codes.
                  </p>
                  <TextInput
                    id="regen-pw"
                    type="password"
                    label="Current Password"
                    value={regenPassword}
                    onChange={(e) => setRegenPassword(e.target.value)}
                  />
                  <TextInput
                    id="regen-totp"
                    label="Or 6-Digit Authenticator Code"
                    value={regenTotp}
                    onChange={(e) =>
                      setRegenTotp(e.target.value.replace(/\D/g, ""))
                    }
                    maxLength={6}
                  />
                  <div className="flex gap-2">
                    <Button type="submit" loading={recoveryBusy}>
                      Confirm Regeneration
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => setShowRegenForm(false)}
                    >
                      Cancel
                    </Button>
                  </div>
                </form>
              ) : null}

              {generatedCodes ? (
                <div className="space-y-3 rounded-xl border border-[var(--artha-accent)]/30 bg-[var(--artha-bg-primary)]/60 p-4">
                  <p className="font-semibold text-[var(--artha-navy)]">
                    Save these recovery codes now. They are shown only once and
                    never stored in your browser.
                  </p>
                  <div className="grid grid-cols-2 gap-2">
                    {generatedCodes.map((c) => (
                      <code
                        key={c}
                        className="rounded-lg border border-[var(--artha-border)] bg-white px-2.5 py-1.5 text-center font-mono text-xs font-semibold text-[var(--artha-navy)]"
                      >
                        {c}
                      </code>
                    ))}
                  </div>
                  <div className="flex gap-2">
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => {
                        void navigator.clipboard.writeText(
                          generatedCodes.join("\n")
                        );
                        setCopiedCodes(true);
                      }}
                    >
                      {copiedCodes ? (
                        <>
                          <Check className="mr-1 h-3.5 w-3.5" />
                          Copied
                        </>
                      ) : (
                        <>
                          <Copy className="mr-1 h-3.5 w-3.5" />
                          Copy Codes
                        </>
                      )}
                    </Button>
                    <Button
                      type="button"
                      onClick={() => setGeneratedCodes(null)}
                    >
                      I Saved Them (Clear)
                    </Button>
                  </div>
                </div>
              ) : null}

              {recoveryMsg ? (
                <p className="font-medium text-emerald-700">{recoveryMsg}</p>
              ) : null}
              {recoveryErr ? (
                <p role="alert" className="font-medium text-red-700">
                  {recoveryErr}
                </p>
              ) : null}
            </CardBody>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
