"""Configurable SMS and Email delivery providers for ARTHA GUARD OTP authentication."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx
from fastapi import status

from app.core.config import get_settings
from app.core.errors import ArthaError

logger = logging.getLogger("artha.guard.providers")


class SMSProvider(Protocol):
    def send_otp(self, *, phone: str, otp_code: str, ttl_seconds: int) -> None: ...


class EmailProvider(Protocol):
    def send_otp(self, *, email: str, otp_code: str, ttl_seconds: int) -> None: ...


@dataclass
class MockDeliveryRecord:
    channel: str
    recipient: str
    ttl_seconds: int
    # Stored in-memory ONLY for local development/test assertions; never logged or returned in API.
    last_code_for_test: str


_LAST_MOCK_DELIVERY: dict[str, MockDeliveryRecord] = {}


def get_last_mock_delivery(channel: str, recipient: str) -> MockDeliveryRecord | None:
    """Test-only helper to inspect mock delivery without exposing OTPs over HTTP."""
    settings = get_settings()
    if settings.env not in {"development", "test"}:
        return None
    return _LAST_MOCK_DELIVERY.get(f"{channel}:{recipient}")


def clear_mock_deliveries() -> None:
    _LAST_MOCK_DELIVERY.clear()


class DevMockSMSProvider:
    """Local development/test SMS provider. Strictly blocked in staging/production."""

    def send_otp(self, *, phone: str, otp_code: str, ttl_seconds: int) -> None:
        settings = get_settings()
        if settings.env not in {"development", "test"}:
            raise RuntimeError("DevMockSMSProvider cannot be enabled in staging or production.")
        _LAST_MOCK_DELIVERY[f"phone:{phone}"] = MockDeliveryRecord(
            channel="phone",
            recipient=phone,
            ttl_seconds=ttl_seconds,
            last_code_for_test=otp_code,
        )
        logger.info("Mock SMS OTP dispatched (recipient masked, env=%s).", settings.env)


class DevMockEmailProvider:
    """Local development/test Email provider. Strictly blocked in staging/production."""

    def send_otp(self, *, email: str, otp_code: str, ttl_seconds: int) -> None:
        settings = get_settings()
        if settings.env not in {"development", "test"}:
            raise RuntimeError("DevMockEmailProvider cannot be enabled in staging or production.")
        _LAST_MOCK_DELIVERY[f"email:{email}"] = MockDeliveryRecord(
            channel="email",
            recipient=email,
            ttl_seconds=ttl_seconds,
            last_code_for_test=otp_code,
        )
        logger.info("Mock Email OTP dispatched (recipient masked, env=%s).", settings.env)


class WebhookOTPProvider:
    """Production-ready HTTP webhook provider with timeout, bounded retry, and safe errors."""

    def __init__(self, *, endpoint_url: str, api_key: str, channel: str) -> None:
        self.endpoint_url = endpoint_url
        self.api_key = api_key
        self.channel = channel

    def send_otp(self, *, recipient: str, otp_code: str, ttl_seconds: int) -> None:
        if not self.endpoint_url.startswith("https://"):
            raise ArthaError(
                code="PROVIDER_NOT_CONFIGURED",
                message="OTP delivery provider is not securely configured.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "channel": self.channel,
            "recipient": recipient,
            "otp_code": otp_code,
            "ttl_seconds": ttl_seconds,
        }
        last_exc: Exception | None = None
        for _ in range(2):  # max 1 retry
            try:
                resp = httpx.post(self.endpoint_url, json=payload, headers=headers, timeout=5.0)
                if 200 <= resp.status_code < 300:
                    return
                last_exc = RuntimeError(f"Provider status {resp.status_code}")
            except httpx.HTTPError as exc:
                last_exc = exc
        logger.error("OTP webhook delivery failed (%s).", type(last_exc).__name__)
        raise ArthaError(
            code="OTP_DELIVERY_FAILED",
            message="Unable to deliver verification code right now. Please try again later.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


def get_sms_provider() -> SMSProvider:
    settings = get_settings()
    if settings.sms_provider == "webhook":
        wh = WebhookOTPProvider(
            endpoint_url=settings.sms_webhook_url,
            api_key=settings.sms_api_key.get_secret_value(),
            channel="phone",
        )

        class _SMSAdapter:
            def send_otp(self, *, phone: str, otp_code: str, ttl_seconds: int) -> None:
                wh.send_otp(recipient=phone, otp_code=otp_code, ttl_seconds=ttl_seconds)

        return _SMSAdapter()
    return DevMockSMSProvider()


def get_email_provider() -> EmailProvider:
    settings = get_settings()
    if settings.email_provider == "webhook":
        wh = WebhookOTPProvider(
            endpoint_url=settings.email_webhook_url,
            api_key=settings.email_api_key.get_secret_value(),
            channel="email",
        )

        class _EmailAdapter:
            def send_otp(self, *, email: str, otp_code: str, ttl_seconds: int) -> None:
                wh.send_otp(recipient=email, otp_code=otp_code, ttl_seconds=ttl_seconds)

        return _EmailAdapter()
    return DevMockEmailProvider()
