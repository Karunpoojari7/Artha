"""Application configuration management with secure defaults and environment validation."""

import os
from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="ARTHA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        if os.getenv("PYTEST_CURRENT_TEST") or os.getenv("ARTHA_ENV") == "test":
            return (init_settings, env_settings, file_secret_settings)
        return (init_settings, env_settings, dotenv_settings, file_secret_settings)

    env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "ARTHA"
    app_version: str = "0.1.0"
    api_prefix: str = "/v1"

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = True

    database_url: str = Field(
        default="postgresql+psycopg://artha:artha_dev_password@localhost:5432/artha_db",
        repr=False,
    )
    redis_url: str = Field(default="redis://localhost:6379/0", repr=False)
    rabbitmq_url: str = Field(
        default="amqp://artha:artha_dev_password@localhost:5672/",
        repr=False,
    )

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    jwt_secret_key: SecretStr = Field(
        default=SecretStr("CHANGE_ME_LOCAL_DEV_ONLY_MIN_32_CHARS"),
        repr=False,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # Phase 1: OTP Policy & Provider Configuration
    otp_ttl_seconds: int = 300
    otp_resend_cooldown_seconds: int = 45
    otp_max_attempts: int = 5
    otp_hmac_secret: SecretStr = Field(
        default=SecretStr("CHANGE_ME_LOCAL_DEV_OTP_HMAC_SECRET_32"),
        repr=False,
    )
    sms_provider: Literal["mock", "webhook", "msg91"] = "mock"
    sms_webhook_url: str = ""
    sms_api_key: SecretStr = Field(default=SecretStr(""), repr=False)
    email_provider: Literal["mock", "webhook", "resend"] = "mock"
    email_webhook_url: str = ""
    email_api_key: SecretStr = Field(default=SecretStr(""), repr=False)
    otp_webhook_allowed_hosts: str = ""

    # MSG91 SMS OTP Configuration
    msg91_authkey: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("ARTHA_MSG91_AUTHKEY", "MSG91_AUTHKEY"),
        repr=False,
    )
    msg91_template_id: str = Field(
        default="",
        validation_alias=AliasChoices("ARTHA_MSG91_TEMPLATE_ID", "MSG91_TEMPLATE_ID"),
    )
    msg91_otp_expiry: int = Field(
        default=5,
        validation_alias=AliasChoices("ARTHA_MSG91_OTP_EXPIRY", "MSG91_OTP_EXPIRY"),
    )
    msg91_otp_length: int = Field(
        default=6,
        validation_alias=AliasChoices("ARTHA_MSG91_OTP_LENGTH", "MSG91_OTP_LENGTH"),
    )

    # Resend Email Configuration
    resend_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("ARTHA_RESEND_API_KEY", "RESEND_API_KEY"),
        repr=False,
    )
    email_from: str = Field(
        default="",
        validation_alias=AliasChoices("ARTHA_EMAIL_FROM", "EMAIL_FROM"),
    )

    # Phase 1: Google OIDC (Authorization Code + PKCE)
    google_client_id: str = Field(
        default="",
        validation_alias=AliasChoices("ARTHA_GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_ID"),
    )
    google_client_secret: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("ARTHA_GOOGLE_CLIENT_SECRET", "GOOGLE_CLIENT_SECRET"),
        repr=False,
    )
    google_redirect_uris: str = (
        "http://localhost:3000/auth/google/callback,"
        "http://127.0.0.1:3000/auth/google/callback,"
        "in.artha.mobile://auth/google/callback"
    )
    google_issuer: str = "https://accounts.google.com"
    google_jwks_url: str = "https://www.googleapis.com/oauth2/v3/certs"

    # WebAuthn Passkeys & Dedicated TOTP Encryption
    webauthn_rp_id: str = "localhost"
    webauthn_rp_name: str = "ARTHA"
    webauthn_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    webauthn_challenge_ttl_seconds: int = 300
    android_package_name: str = "in.artha.mobile.artha_mobile"
    android_sha256_fingerprints: str = ""
    totp_encryption_key: SecretStr = Field(
        default=SecretStr("CHANGE_ME_LOCAL_DEV_ONLY_TOTP_AES_KEY_32"),
        repr=False,
    )
    totp_issuer_name: str = "ARTHA"
    enforce_privileged_mfa: bool = True
    step_up_max_age_seconds: int = 900

    @property
    def webauthn_origin_list(self) -> list[str]:
        return [u.strip() for u in self.webauthn_origins.split(",") if u.strip()]

    @property
    def google_redirect_uri_list(self) -> list[str]:
        return [u.strip() for u in self.google_redirect_uris.split(",") if u.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def otp_webhook_allowed_host_set(self) -> frozenset[str]:
        return frozenset(
            h.strip().lower() for h in self.otp_webhook_allowed_hosts.split(",") if h.strip()
        )

    # Model 1: Scam Detection Engine Configuration
    scam_max_url_length: int = 2048
    scam_max_message_length: int = 10000
    scam_max_urls_per_message: int = 10
    scam_scan_retention_days: int = 90
    scam_threat_intel_enabled: bool = True
    scam_threat_intel_provider: Literal["mock", "http", "disabled"] = "mock"
    scam_threat_intel_endpoint: str = ""
    scam_threat_intel_api_key: SecretStr = Field(default=SecretStr(""), repr=False)
    scam_threat_intel_allowed_hosts: str = ""
    scam_threat_intel_timeout_seconds: float = 2.0
    scam_threat_intel_cache_ttl_seconds: int = 300
    scam_threat_intel_rate_limit_per_min: int = 60
    scam_threat_intel_max_retries: int = 1
    web_risk_enabled: bool = False
    web_risk_api_key: SecretStr = Field(default=SecretStr(""), repr=False)
    web_risk_endpoint: str = "https://webrisk.googleapis.com/v1/uris:search"
    web_risk_timeout_seconds: float = 3.0
    urlhaus_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("URLHAUS_ENABLED", "ARTHA_URLHAUS_ENABLED"),
    )
    urlhaus_auth_key: SecretStr = Field(
        default=SecretStr(""),
        repr=False,
        validation_alias=AliasChoices("URLHAUS_AUTH_KEY", "ARTHA_URLHAUS_AUTH_KEY"),
    )
    urlhaus_endpoint: str = "https://urlhaus-api.abuse.ch/v1/url/"
    urlhaus_timeout_seconds: float = 3.0

    @property
    def scam_threat_intel_allowed_host_set(self) -> frozenset[str]:
        return frozenset(
            h.strip().lower()
            for h in self.scam_threat_intel_allowed_hosts.split(",")
            if h.strip()
        )

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        secret = self.jwt_secret_key.get_secret_value()
        if (
            self.env in {"staging", "production"}
            and ("CHANGE_ME" in secret or len(secret) < 32)
        ):
            raise ValueError(
                "ARTHA_JWT_SECRET_KEY must be a non-default secret of at least 32 characters "
                "in staging or production."
            )
        otp_secret = self.otp_hmac_secret.get_secret_value()
        if (
            self.env in {"staging", "production"}
            and ("CHANGE_ME" in otp_secret or len(otp_secret) < 32)
        ):
            raise ValueError(
                "ARTHA_OTP_HMAC_SECRET must be a non-default secret of at least 32 characters "
                "in staging or production."
            )
        totp_key = self.totp_encryption_key.get_secret_value()
        if self.env in {"staging", "production"}:
            if "CHANGE_ME" in totp_key or len(totp_key) < 32:
                raise ValueError(
                    "ARTHA_TOTP_ENCRYPTION_KEY must be a non-default key of at least 32 characters "
                    "in staging or production."
                )
            if totp_key in {secret, otp_secret}:
                raise ValueError(
                    "ARTHA_TOTP_ENCRYPTION_KEY must be separate from JWT and OTP HMAC secrets."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
