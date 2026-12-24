/**
 * Browser WebAuthn (FIDO2 Passkey) helpers for binary base64url conversion
 * and credential serialization. Never simulates or fakes biometric checks.
 */

export function isWebAuthnSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.PublicKeyCredential !== "undefined" &&
    typeof navigator !== "undefined" &&
    typeof navigator.credentials !== "undefined"
  );
}

export function base64urlToBuffer(b64url: string): ArrayBuffer {
  const padded = b64url.replace(/-/g, "+").replace(/_/g, "/") +
    "=".repeat((4 - (b64url.length % 4)) % 4);
  const binary = window.atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes.buffer;
}

export function bufferToBase64url(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.byteLength; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return window
    .btoa(binary)
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/g, "");
}

interface CredentialDescriptorInput {
  id: string;
  type: PublicKeyCredentialType;
  transports?: AuthenticatorTransport[];
}

export function prepareRegistrationOptions(
  options: Record<string, unknown>
): PublicKeyCredentialCreationOptions {
  const userObj = options.user as Record<string, unknown>;
  const excludeList = (options.excludeCredentials as CredentialDescriptorInput[] | undefined) ?? [];

  return {
    ...(options as unknown as PublicKeyCredentialCreationOptions),
    challenge: base64urlToBuffer(String(options.challenge)),
    user: {
      ...(userObj as unknown as PublicKeyCredentialUserEntity),
      id: base64urlToBuffer(String(userObj.id)),
    },
    excludeCredentials: excludeList.map((c) => ({
      ...c,
      id: base64urlToBuffer(c.id),
    })),
  };
}

export function serializeRegistrationCredential(
  cred: PublicKeyCredential
): Record<string, unknown> {
  const response = cred.response as AuthenticatorAttestationResponse & {
    getTransports?: () => string[];
  };
  return {
    id: cred.id,
    rawId: bufferToBase64url(cred.rawId),
    type: cred.type,
    response: {
      clientDataJSON: bufferToBase64url(response.clientDataJSON),
      attestationObject: bufferToBase64url(response.attestationObject),
      transports:
        typeof response.getTransports === "function"
          ? response.getTransports()
          : [],
    },
  };
}

export function prepareAuthenticationOptions(
  options: Record<string, unknown>
): PublicKeyCredentialRequestOptions {
  const allowList = (options.allowCredentials as CredentialDescriptorInput[] | undefined) ?? undefined;
  return {
    ...(options as unknown as PublicKeyCredentialRequestOptions),
    challenge: base64urlToBuffer(String(options.challenge)),
    ...(allowList
      ? {
          allowCredentials: allowList.map((c) => ({
            ...c,
            id: base64urlToBuffer(c.id),
          })),
        }
      : {}),
  };
}

export function serializeAuthenticationCredential(
  cred: PublicKeyCredential
): Record<string, unknown> {
  const response = cred.response as AuthenticatorAssertionResponse;
  return {
    id: cred.id,
    rawId: bufferToBase64url(cred.rawId),
    type: cred.type,
    response: {
      clientDataJSON: bufferToBase64url(response.clientDataJSON),
      authenticatorData: bufferToBase64url(response.authenticatorData),
      signature: bufferToBase64url(response.signature),
      userHandle: response.userHandle
        ? bufferToBase64url(response.userHandle)
        : null,
    },
  };
}

export function mapWebAuthnBrowserError(err: unknown): string {
  if (err instanceof DOMException) {
    switch (err.name) {
      case "NotAllowedError":
        return "Passkey prompt was cancelled or timed out.";
      case "InvalidStateError":
        return "This passkey is already registered on this device.";
      case "NotSupportedError":
        return "Passkeys are not supported on this browser or device.";
      case "SecurityError":
        return "Passkeys require a secure origin (HTTPS or localhost).";
      default:
        return err.message || "Passkey operation failed on this device.";
    }
  }
  return "Passkey operation could not be completed.";
}
