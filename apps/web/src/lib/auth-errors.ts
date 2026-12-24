import { ApiError } from "@/lib/api";

export function mapAuthErrorMessage(
  err: unknown,
  context:
    | "google"
    | "email"
    | "phone"
    | "password"
    | "otp"
    | "passkey"
    | "mfa"
    | "recovery"
    | "reset" = "password"
): string {
  if (err instanceof ApiError) {
    switch (err.code) {
      case "GOOGLE_OIDC_NOT_CONFIGURED":
        return "Google authentication is not configured.";
      case "PROVIDER_NOT_CONFIGURED":
      case "OTP_DELIVERY_FAILED":
      case "PROVIDER_HOST_NOT_ALLOWLISTED":
      case "PROVIDER_SSRF_BLOCKED":
        return context === "email" || context === "reset"
          ? "Email delivery is unavailable."
          : "SMS delivery is unavailable.";
      case "INVALID_OTP":
        return "Invalid verification code.";
      case "OTP_EXPIRED":
        return "Verification code expired.";
      case "OTP_MAX_ATTEMPTS":
      case "OTP_RESEND_COOLDOWN":
      case "RATE_LIMIT_EXCEEDED":
        return "Too many attempts.";
      case "INVALID_CREDENTIALS":
        return "Invalid login credentials.";
      case "ACCOUNT_INACTIVE":
      case "ACCOUNT_DISABLED":
        return "This account is currently inactive.";
      case "INVALID_EMAIL":
        return "Please enter a valid email address.";
      case "INVALID_PHONE":
        return "Please enter a valid mobile number with country code.";
      case "RATE_LIMITER_UNAVAILABLE":
      case "CHALLENGE_STORE_UNAVAILABLE":
        if (err instanceof TypeError) {
    return "Network unavailable. Check your connection and try again.";
  }
  return "Authentication service unavailable.";
      case "WEBAUTHN_CHALLENGE_INVALID":
        return "Passkey challenge expired or already used. Please try again.";
      case "WEBAUTHN_CREDENTIAL_INVALID":
        return "This passkey is not recognized or has been revoked.";
      case "WEBAUTHN_VERIFICATION_FAILED":
        return "Passkey verification failed.";
      case "WEBAUTHN_CLONED_CREDENTIAL":
        return "Passkey security check failed (counter regression detected).";
      case "PASSKEY_ALREADY_REGISTERED":
        return "This passkey is already registered on your account.";
      case "PASSKEY_NOT_FOUND":
        return "Passkey not found.";
      case "MFA_CHALLENGE_INVALID":
        return "MFA challenge expired or invalid. Please sign in again.";
      case "MFA_FACTOR_REQUIRED":
        return "Enter a 6-digit authenticator code or recovery code.";
      case "MFA_ENROLLMENT_REQUIRED":
        return "Mandatory MFA enrollment is required for your role.";
      case "MFA_VERIFICATION_REQUIRED":
        return "Multi-factor authentication is required.";
      case "FRESH_AUTH_REQUIRED":
        return "Please sign in again recently to perform this sensitive action.";
      case "INVALID_TOTP_CODE":
        return "Invalid or expired 6-digit authenticator code.";
      case "TOTP_CODE_REUSED":
        return "This code was already used. Wait for the next 30-second code.";
      case "TOTP_ALREADY_ENABLED":
        return "Authenticator app is already enabled.";
      case "TOTP_NOT_ENABLED":
        return "Authenticator app is not currently enabled.";
      case "INVALID_RECOVERY_CODE":
        return "Invalid or already used recovery code.";
      case "PRIVILEGED_MFA_RECOVERY_RESTRICTED":
        return "Privileged accounts require administrator-assisted MFA reset.";
      case "REAUTHENTICATION_REQUIRED":
      case "REAUTHENTICATION_FAILED":
        return "Please verify your current password or authenticator code.";
      default:
        if (err.status >= 500) {
          if (err instanceof TypeError) {
    return "Network unavailable. Check your connection and try again.";
  }
  return "Authentication service unavailable.";
        }
        return err.message;
    }
  }
  if (err instanceof TypeError) {
    return "Network unavailable. Check your connection and try again.";
  }
  return "Authentication service unavailable.";
}
