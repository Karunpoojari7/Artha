import { ApiError } from "@/lib/api";

export function mapAuthErrorMessage(
  err: unknown,
  context: "google" | "email" | "phone" | "password" | "otp" = "password"
): string {
  if (err instanceof ApiError) {
    switch (err.code) {
      case "GOOGLE_OIDC_NOT_CONFIGURED":
        return "Google authentication is not configured.";
      case "PROVIDER_NOT_CONFIGURED":
      case "OTP_DELIVERY_FAILED":
      case "PROVIDER_HOST_NOT_ALLOWLISTED":
      case "PROVIDER_SSRF_BLOCKED":
        return context === "email"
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
        return "Authentication service unavailable.";
      default:
        if (err.status >= 500) {
          return "Authentication service unavailable.";
        }
        return err.message;
    }
  }
  return "Authentication service unavailable.";
}
