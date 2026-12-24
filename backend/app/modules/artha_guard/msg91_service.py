"""Asynchronous MSG91 v5 SMS OTP service with strict response validation and safe logging."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx
from fastapi import status

from app.core.config import get_settings
from app.core.errors import ArthaError

logger = logging.getLogger("artha.guard.msg91")

MSG91_SEND_URL = "https://control.msg91.com/api/v5/otp"
MSG91_VERIFY_URL = "https://control.msg91.com/api/v5/otp/verify"
MSG91_RETRY_URL = "https://control.msg91.com/api/v5/otp/retry"


def _format_msg91_mobile(e164_phone: str) -> str:
    """Convert E.164 phone (e.g. +919876543210) to MSG91 digits format (919876543210)."""
    return "".join(ch for ch in e164_phone if ch.isdigit())


def _require_msg91_config() -> tuple[str, str, int, int]:
    settings = get_settings()
    authkey = settings.msg91_authkey.get_secret_value().strip()
    template_id = settings.msg91_template_id.strip()
    if not authkey or not template_id:
        raise ArthaError(
            code="PROVIDER_NOT_CONFIGURED",
            message="SMS delivery provider (MSG91) is not configured.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return authkey, template_id, settings.msg91_otp_expiry, settings.msg91_otp_length


class MSG91Service:
    """Reusable async client for MSG91-managed OTP send, verify, and retry APIs."""

    def __init__(self, *, timeout_seconds: float = 6.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def send_otp(self, *, phone: str) -> dict[str, Any]:
        authkey, template_id, otp_expiry, otp_length = _require_msg91_config()
        mobile = _format_msg91_mobile(phone)
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds, follow_redirects=False
            ) as client:
                resp = await client.post(
                    MSG91_SEND_URL,
                    headers={"authkey": authkey, "Content-Type": "application/json"},
                    params={
                        "template_id": template_id,
                        "mobile": mobile,
                        "otp_expiry": str(otp_expiry),
                        "otp_length": str(otp_length),
                    },
                    json={},
                )
        except httpx.TimeoutException:
            logger.warning("MSG91 send_otp timed out.")
            raise ArthaError(
                code="OTP_DELIVERY_FAILED",
                message="SMS verification service timed out. Please try again.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            ) from None
        except httpx.HTTPError as exc:
            logger.error("MSG91 send_otp transport error (%s).", type(exc).__name__)
            raise ArthaError(
                code="OTP_DELIVERY_FAILED",
                message="Unable to deliver SMS verification code right now.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from None

        data = _safe_json(resp)
        if resp.status_code != 200 or str(data.get("type", "")).lower() != "success":
            logger.warning("MSG91 send_otp rejected (status=%s).", resp.status_code)
            raise ArthaError(
                code="OTP_DELIVERY_FAILED",
                message="Unable to deliver SMS verification code right now.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        logger.info("MSG91 OTP dispatched successfully.")
        return {"status": "sent"}

    async def verify_otp(self, *, phone: str, otp_code: str) -> bool:
        authkey, _, _, _ = _require_msg91_config()
        mobile = _format_msg91_mobile(phone)
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds, follow_redirects=False
            ) as client:
                resp = await client.get(
                    MSG91_VERIFY_URL,
                    headers={"authkey": authkey},
                    params={"mobile": mobile, "otp": otp_code.strip()},
                )
        except httpx.TimeoutException:
            logger.warning("MSG91 verify_otp timed out.")
            raise ArthaError(
                code="OTP_DELIVERY_FAILED",
                message="SMS verification service timed out. Please try again.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            ) from None
        except httpx.HTTPError as exc:
            logger.error("MSG91 verify_otp transport error (%s).", type(exc).__name__)
            raise ArthaError(
                code="OTP_DELIVERY_FAILED",
                message="Unable to verify SMS code right now.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from None

        data = _safe_json(resp)
        # MSG91 may return HTTP 200 with {"type": "error", "message": "OTP not match"}
        if resp.status_code == 200 and str(data.get("type", "")).lower() == "success":
            logger.info("MSG91 OTP verified successfully.")
            return True

        msg_text = str(data.get("message", "")).lower()
        if "expired" in msg_text:
            raise ArthaError(
                code="OTP_EXPIRED",
                message="The verification code has expired. Please request a new code.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        logger.info("MSG91 OTP verification failed (status=%s).", resp.status_code)
        raise ArthaError(
            code="INVALID_OTP",
            message="The verification code is invalid or has already been used.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    async def resend_otp(self, *, phone: str, retry_type: str = "text") -> dict[str, Any]:
        authkey, _, _, _ = _require_msg91_config()
        mobile = _format_msg91_mobile(phone)
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds, follow_redirects=False
            ) as client:
                resp = await client.get(
                    MSG91_RETRY_URL,
                    headers={"authkey": authkey},
                    params={"mobile": mobile, "retrytype": retry_type},
                )
        except httpx.TimeoutException:
            logger.warning("MSG91 resend_otp timed out.")
            raise ArthaError(
                code="OTP_DELIVERY_FAILED",
                message="SMS verification service timed out. Please try again.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            ) from None
        except httpx.HTTPError as exc:
            logger.error("MSG91 resend_otp transport error (%s).", type(exc).__name__)
            raise ArthaError(
                code="OTP_DELIVERY_FAILED",
                message="Unable to resend SMS verification code right now.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from None

        data = _safe_json(resp)
        if resp.status_code != 200 or str(data.get("type", "")).lower() != "success":
            logger.warning("MSG91 resend_otp rejected (status=%s).", resp.status_code)
            raise ArthaError(
                code="OTP_DELIVERY_FAILED",
                message="Unable to resend SMS verification code right now.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        logger.info("MSG91 OTP resent successfully.")
        return {"status": "resent"}


def _safe_json(resp: httpx.Response) -> dict[str, Any]:
    try:
        parsed = resp.json()
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


def _run_sync(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


msg91_service = MSG91Service()


def send_msg91_otp_sync(phone: str) -> dict[str, Any]:
    return _run_sync(msg91_service.send_otp(phone=phone))


def verify_msg91_otp_sync(phone: str, otp_code: str) -> bool:
    return _run_sync(msg91_service.verify_otp(phone=phone, otp_code=otp_code))


def resend_msg91_otp_sync(phone: str) -> dict[str, Any]:
    return _run_sync(msg91_service.resend_otp(phone=phone))
