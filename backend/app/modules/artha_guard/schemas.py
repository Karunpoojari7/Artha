"""Pydantic schemas for ARTHA GUARD authentication and user profile endpoints."""

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^\+?[1-9]\d{7,14}$")


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=10, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not _PHONE_RE.match(cleaned):
            raise ValueError("Invalid phone number format; use E.164 digits.")
        return cleaned

    @model_validator(mode="after")
    def validate_identifier_present(self) -> "RegisterRequest":
        if not self.email and not self.phone:
            raise ValueError("At least one of email or phone must be provided.")
        return self


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class BrowserTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None
    phone: str | None
    display_name: str | None
    role: str
    status: str
    email_verified: bool = False
    phone_verified: bool = False
    onboarding_completed_at: datetime | None = None
    terms_accepted_version: str | None = None
    terms_accepted_at: datetime | None = None
    preferences: dict[str, object]
    created_at: datetime


class UpdateProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=120)
    preferences: dict[str, object] | None = None


class DeletionRequestResponse(BaseModel):
    status: str
    message: str


class EmailOtpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    purpose: Literal["login", "register", "recovery", "identity_change"] = "login"


class EmailOtpVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: Literal["login", "register", "recovery", "identity_change"] = "login"


class PhoneOtpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(min_length=6, max_length=32)
    country_code: str = Field(default="+91", min_length=2, max_length=6)
    purpose: Literal["login", "register", "recovery", "identity_change"] = "login"


class PhoneOtpVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(min_length=6, max_length=32)
    country_code: str = Field(default="+91", min_length=2, max_length=6)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: Literal["login", "register", "recovery", "identity_change"] = "login"


class OtpRequestResponse(BaseModel):
    status: str
    message: str
    expires_in_seconds: int
    cooldown_seconds: int


class GoogleStartResponse(BaseModel):
    authorization_url: str
    state: str


class MobileGoogleStartResponse(BaseModel):
    authorization_url: str
    state: str
    binding_secret: str


class GoogleCallbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=4, max_length=2048)
    state: str = Field(min_length=8, max_length=256)
    redirect_uri: str = Field(min_length=8, max_length=512)


class MobileGoogleCallbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=4, max_length=2048)
    state: str = Field(min_length=8, max_length=256)
    redirect_uri: str = Field(min_length=8, max_length=512)
    binding_secret: str = Field(min_length=16, max_length=256)


class AccountSetupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=2, max_length=120)
    accept_terms: bool
    terms_version: str = Field(default="2026-v1", min_length=2, max_length=32)
    security_alerts_enabled: bool = True
    biometric_unlock_preferred: bool = False


class SessionSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    token_family_id: uuid.UUID
    device_name: str | None = None
    platform: str | None = None
    last_used_at: datetime | None = None
    revoke_reason: str | None = None
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime


class SessionRevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token_family_id: uuid.UUID | None = None
    revoke_all: bool = False


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)


class PasswordResetConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    new_password: str = Field(min_length=10, max_length=128)


class PasswordResetResponse(BaseModel):
    status: str
    message: str


class PasskeyChallengeResponse(BaseModel):
    challenge_id: str
    options: dict[str, object]


class PasskeyRegisterVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=8, max_length=128)
    credential: dict[str, object]
    device_name: str | None = Field(default="Passkey", max_length=120)


class PasskeyAuthOptionsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str | None = Field(default=None, max_length=320)


class PasskeyAuthVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=8, max_length=128)
    credential: dict[str, object]


class PasskeyRenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_name: str = Field(min_length=1, max_length=120)


class PasskeySummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    credential_id: str
    device_name: str
    transports: list[str]
    sign_count: int
    backup_eligible: bool
    backup_state: bool
    last_used_at: datetime | None
    created_at: datetime


class TotpStatusResponse(BaseModel):
    enabled: bool
    verified_at: datetime | None = None
    created_at: datetime | None = None


class TotpEnrollStartResponse(BaseModel):
    manual_entry_key: str
    provisioning_uri: str
    issuer: str
    account_name: str


class TotpCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class TotpVerifyResponse(BaseModel):
    verified: bool


class TotpReauthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str | None = Field(default=None, min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=6, pattern=r"^\d{6}$")


class RecoveryCodesStatusResponse(BaseModel):
    remaining_count: int
    batch_id: uuid.UUID | None = None
    created_at: datetime | None = None


class RecoveryCodesGeneratedResponse(BaseModel):
    batch_id: uuid.UUID
    codes: list[str]
    count: int


class RecoveryAccountVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)
    recovery_code: str = Field(min_length=8, max_length=32)
    revoke_lost_passkeys: bool = True
    reset_totp: bool = False


class AdminMfaResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_user_id: uuid.UUID
    revoke_passkeys: bool = True
    disable_totp: bool = True
    revoke_recovery_codes: bool = True
    reason: str = Field(default="Administrative MFA recovery", min_length=4, max_length=160)


class AdminMfaResetResponse(BaseModel):
    target_user_id: str
    revoked_sessions: int
    status: str


class MfaChallengeResponse(BaseModel):
    mfa_required: bool = True
    mfa_challenge_token: str
    available_methods: list[str]
    expires_in: int


class MfaVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mfa_challenge_token: str = Field(min_length=16, max_length=2048)
    totp_code: str | None = Field(default=None, min_length=6, max_length=6, pattern=r"^\d{6}$")
    recovery_code: str | None = Field(default=None, min_length=8, max_length=32)
