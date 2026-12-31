"""Reusable Resend transactional email service for ARTHA GUARD verification and security alerts."""

from __future__ import annotations

import asyncio
import html
import logging
from typing import Any

import httpx
from fastapi import status

from app.core.config import get_settings
from app.core.errors import ArthaError

logger = logging.getLogger("artha.guard.resend")

RESEND_EMAILS_URL = "https://api.resend.com/emails"


def _require_resend_config() -> tuple[str, str]:
    settings = get_settings()
    api_key = settings.resend_api_key.get_secret_value().strip()
    email_from = settings.email_from.strip()
    if not api_key or not email_from:
        raise ArthaError(
            code="PROVIDER_NOT_CONFIGURED",
            message="Email delivery provider (Resend) is not configured.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return api_key, email_from


def render_email_template(
    template: str,
    *,
    otp_code: str | None = None,
    ttl_minutes: int = 5,
    event_summary: str | None = None,
    ip_hint: str | None = None,
) -> tuple[str, str, str]:
    """Build escaped HTML and plain-text email templates for ARTHA GUARD."""
    safe_code = html.escape(otp_code or "")
    safe_summary = html.escape(event_summary or "Account security activity detected.")
    safe_ip = html.escape(ip_hint or "Unknown")

    if template == "verification":
        subject = "ARTHA Verification Code"
        text = (
            f"Your ARTHA verification code is {otp_code}. "
            f"It expires in {ttl_minutes} minutes. Never share this code."
        )
        body_html = (
            "<h2>ARTHA Email Verification</h2>"
            f"<p>Your verification code is: <strong style='font-size:20px'>{safe_code}</strong></p>"
            f"<p>This code expires in {ttl_minutes} minutes. Never share it with anyone.</p>"
        )
    elif template == "password_reset":
        subject = "ARTHA Password Reset Code"
        text = (
            f"Your ARTHA password reset code is {otp_code}. "
            f"It expires in {ttl_minutes} minutes. If you did not request this, ignore this email."
        )
        body_html = (
            "<h2>ARTHA Password Reset</h2>"
            f"<p>Your password reset code is: <strong style='font-size:20px'>{safe_code}</strong></p>"
            f"<p>This code expires in {ttl_minutes} minutes. If you did not request a reset, ignore this message.</p>"
        )
    elif template == "suspicious_login":
        subject = "ARTHA Security Alert: Suspicious Sign-In Activity"
        text = f"ARTHA Security Alert: {event_summary} (Source IP: {ip_hint}). Review your active sessions immediately."
        body_html = (
            "<h2>ARTHA Suspicious Sign-In Alert</h2>"
            f"<p>{safe_summary}</p>"
            f"<p>Source IP: <code>{safe_ip}</code></p>"
            "<p>If this was not you, revoke your active sessions and reset your password immediately.</p>"
        )
    else:
        subject = "ARTHA Security Notification"
        text = f"ARTHA Security Notification: {event_summary}"
        body_html = (
            "<h2>ARTHA Security Notification</h2>"
            f"<p>{safe_summary}</p>"
        )

    wrapped_html = (
        "<div style='font-family:Inter,Arial,sans-serif;color:#102344;background:#E8F6FF;padding:24px'>"
        "<div style='max-width:520px;margin:0 auto;background:#FFFFFF;border:1px solid #D6E6F5;"
        "border-radius:12px;padding:24px'>"
        f"{body_html}"
        "<hr style='border:none;border-top:1px solid #E2E8F0;margin:20px 0'/>"
        "<p style='font-size:12px;color:#476085'>ARTHA Financial Crime Intelligence Platform</p>"
        "</div></div>"
    )
    return subject, wrapped_html, text


class ResendEmailService:
    """Reusable async Resend email client with strict error handling and no sensitive logging."""

    _shared_client: httpx.AsyncClient | None = None

    def __init__(self, *, timeout_seconds: float = 5.0) -> None:
        self.timeout_seconds = timeout_seconds

    @classmethod
    def _get_client(cls, timeout_seconds: float) -> httpx.AsyncClient:
        if cls._shared_client is None or cls._shared_client.is_closed:
            cls._shared_client = httpx.AsyncClient(
                timeout=httpx.Timeout(timeout_seconds, connect=2.5),
                follow_redirects=False,
            )
        return cls._shared_client

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> dict[str, Any]:
        api_key, email_from = _require_resend_config()
        try:
            client = self._get_client(self.timeout_seconds)
            resp = await client.post(
                RESEND_EMAILS_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": email_from,
                    "to": [to_email],
                    "subject": subject,
                    "html": html_body,
                    "text": text_body,
                },
            )
        except httpx.TimeoutException:
            logger.warning("Resend email request timed out.")
            raise ArthaError(
                code="EMAIL_DELIVERY_FAILED",
                message="Email delivery service timed out. Please try again.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            ) from None
        except httpx.HTTPError as exc:
            logger.error("Resend email transport error (%s).", type(exc).__name__)
            raise ArthaError(
                code="EMAIL_DELIVERY_FAILED",
                message="Unable to deliver email right now.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from None

        if resp.status_code == 429:
            logger.warning("Resend email rate-limited (status=429).")
            raise ArthaError(
                code="RATE_LIMIT_EXCEEDED",
                message="Email delivery rate limit reached. Please try again shortly.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if resp.status_code == 401:
            logger.error("Resend authentication failed (status=401).")
            raise ArthaError(
                code="PROVIDER_NOT_CONFIGURED",
                message="Email delivery provider credentials are invalid.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if resp.status_code == 403:
            logger.warning(
                "Resend email rejected (status=403; verify sender domain or testing-mode recipient)."
            )
            raise ArthaError(
                code="EMAIL_DELIVERY_FAILED",
                message="Unable to deliver email right now.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if resp.status_code not in {200, 201, 202}:
            logger.warning("Resend email rejected (status=%s).", resp.status_code)
            raise ArthaError(
                code="EMAIL_DELIVERY_FAILED",
                message="Unable to deliver email right now.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        logger.info("Resend email dispatched successfully.")
        try:
            parsed = resp.json()
            return parsed if isinstance(parsed, dict) else {"status": "sent"}
        except ValueError:
            return {"status": "sent"}

    async def send_verification_email(self, *, to_email: str, otp_code: str, ttl_seconds: int) -> dict[str, Any]:
        ttl_minutes = max(1, ttl_seconds // 60)
        subject, html_body, text_body = render_email_template(
            "verification", otp_code=otp_code, ttl_minutes=ttl_minutes
        )
        return await self.send_email(
            to_email=to_email, subject=subject, html_body=html_body, text_body=text_body
        )

    async def send_password_reset_email(self, *, to_email: str, otp_code: str, ttl_seconds: int) -> dict[str, Any]:
        ttl_minutes = max(1, ttl_seconds // 60)
        subject, html_body, text_body = render_email_template(
            "password_reset", otp_code=otp_code, ttl_minutes=ttl_minutes
        )
        return await self.send_email(
            to_email=to_email, subject=subject, html_body=html_body, text_body=text_body
        )

    async def send_security_notification(self, *, to_email: str, event_summary: str) -> dict[str, Any]:
        subject, html_body, text_body = render_email_template(
            "security_notification", event_summary=event_summary
        )
        return await self.send_email(
            to_email=to_email, subject=subject, html_body=html_body, text_body=text_body
        )

    async def send_suspicious_login_notification(
        self, *, to_email: str, event_summary: str, ip_hint: str
    ) -> dict[str, Any]:
        subject, html_body, text_body = render_email_template(
            "suspicious_login", event_summary=event_summary, ip_hint=ip_hint
        )
        return await self.send_email(
            to_email=to_email, subject=subject, html_body=html_body, text_body=text_body
        )


def _run_sync(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


resend_service = ResendEmailService()


def send_resend_otp_sync(*, to_email: str, otp_code: str, ttl_seconds: int, purpose: str = "login") -> dict[str, Any]:
    if purpose == "recovery":
        return _run_sync(
            resend_service.send_password_reset_email(
                to_email=to_email, otp_code=otp_code, ttl_seconds=ttl_seconds
            )
        )
    return _run_sync(
        resend_service.send_verification_email(
            to_email=to_email, otp_code=otp_code, ttl_seconds=ttl_seconds
        )
    )
