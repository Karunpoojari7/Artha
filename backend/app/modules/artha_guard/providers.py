"""Configurable SMS and Email delivery providers for ARTHA GUARD OTP authentication."""

from __future__ import annotations

import ipaddress
import logging
import socket
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlparse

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


def _is_disallowed_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_webhook_url(
    endpoint_url: str, *, allowed_hosts: frozenset[str]
) -> tuple[str, str, int, str]:
    """Enforce HTTPS, non-empty allowlist, and non-private DNS resolution; return pinned IP."""
    parsed = urlparse(endpoint_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ArthaError(
            code="PROVIDER_NOT_CONFIGURED",
            message="OTP delivery provider must use HTTPS with a valid hostname.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    host = parsed.hostname.lower()
    if not allowed_hosts or host not in allowed_hosts:
        raise ArthaError(
            code="PROVIDER_HOST_NOT_ALLOWLISTED",
            message="OTP delivery provider host is not allowlisted.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    port = parsed.port or 443
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        raise ArthaError(
            code="OTP_DELIVERY_FAILED",
            message="Unable to resolve OTP delivery provider.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from None
    validated_ip: str | None = None
    for info in infos:
        sockaddr = info[4]
        if isinstance(sockaddr, tuple) and sockaddr:
            ip_str = str(sockaddr[0])
            if _is_disallowed_ip(ip_str):
                raise ArthaError(
                    code="PROVIDER_SSRF_BLOCKED",
                    message="OTP delivery provider resolved to a disallowed IP range.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            if validated_ip is None:
                validated_ip = ip_str
    if not validated_ip:
        raise ArthaError(
            code="OTP_DELIVERY_FAILED",
            message="Unable to resolve a valid public IP for OTP delivery provider.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    path_query = parsed.path or "/"
    if parsed.query:
        path_query = f"{path_query}?{parsed.query}"
    return host, validated_ip, port, path_query


class WebhookOTPProvider:
    """Production-ready HTTP webhook provider with IP-pinned SSRF guard, TLS SNI, and safe errors."""

    def __init__(self, *, endpoint_url: str, api_key: str, channel: str) -> None:
        self.endpoint_url = endpoint_url
        self.api_key = api_key
        self.channel = channel

    def send_otp(self, *, recipient: str, otp_code: str, ttl_seconds: int) -> None:
        settings = get_settings()
        host, pinned_ip, port, path_query = validate_webhook_url(
            self.endpoint_url, allowed_hosts=settings.otp_webhook_allowed_host_set
        )
        ip_host = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
        pinned_url = f"https://{ip_host}:{port}{path_query}"
        headers = {"Content-Type": "application/json", "Host": host}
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
                resp = httpx.post(
                    pinned_url,
                    json=payload,
                    headers=headers,
                    timeout=5.0,
                    follow_redirects=False,
                    verify=True,
                    extensions={"sni_hostname": host},
                )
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
    if settings.sms_provider == "msg91":
        from app.modules.artha_guard.msg91_service import send_msg91_otp_sync

        class _MSG91Adapter:
            def send_otp(self, *, phone: str, otp_code: str, ttl_seconds: int) -> None:
                send_msg91_otp_sync(phone)

        return _MSG91Adapter()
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
    if settings.env in {"staging", "production"}:
        raise ArthaError(
            code="PROVIDER_NOT_CONFIGURED",
            message="SMS delivery is unavailable.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return DevMockSMSProvider()


def get_email_provider(purpose: str = "login") -> EmailProvider:
    settings = get_settings()
    if settings.email_provider == "resend":
        from app.modules.artha_guard.resend_service import send_resend_otp_sync

        class _ResendAdapter:
            def send_otp(self, *, email: str, otp_code: str, ttl_seconds: int) -> None:
                send_resend_otp_sync(
                    to_email=email,
                    otp_code=otp_code,
                    ttl_seconds=ttl_seconds,
                    purpose=purpose,
                )

        return _ResendAdapter()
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
    if settings.env in {"staging", "production"}:
        raise ArthaError(
            code="PROVIDER_NOT_CONFIGURED",
            message="Email delivery is unavailable.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return DevMockEmailProvider()
