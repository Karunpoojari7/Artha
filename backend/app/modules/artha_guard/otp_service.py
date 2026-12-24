"""Cryptographic OTP generation, keyed HMAC hashing, rate limiting, and verification."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import OtpChallenge, User
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.providers import get_email_provider, get_sms_provider
from app.modules.artha_guard.schemas import TokenResponse
from app.modules.artha_guard.service import _issue_session_tokens

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def normalize_email(raw: str) -> str:
    cleaned = raw.strip().lower()
    if not _EMAIL_RE.match(cleaned) or len(cleaned) > 320:
        raise ArthaError(
            code="INVALID_EMAIL",
            message="Please enter a valid email address.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return cleaned


def normalize_phone(raw: str, default_country_code: str = "+91") -> str:
    stripped = re.sub(r"[\s\-()]+", "", raw.strip())
    if not stripped.startswith("+"):
        cc = default_country_code if default_country_code.startswith("+") else f"+{default_country_code}"
        stripped = f"{cc}{stripped.lstrip('0')}"
    if not _PHONE_E164_RE.match(stripped):
        raise ArthaError(
            code="INVALID_PHONE",
            message="Please enter a valid mobile number with country code.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return stripped


def _hash_otp(*, channel: str, purpose: str, identifier: str, otp_code: str) -> str:
    settings = get_settings()
    secret = settings.otp_hmac_secret.get_secret_value().encode("utf-8")
    msg = f"{channel}:{purpose}:{identifier}:{otp_code}".encode()
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def request_otp(
    db: Session,
    *,
    channel: str,
    raw_identifier: str,
    client_ip: str,
    purpose: str = "login",
    default_country_code: str = "+91",
) -> dict[str, object]:
    """Issue a single-use 6-digit OTP with cooldown, rate limiting, and neutral response."""
    settings = get_settings()
    identifier = (
        normalize_email(raw_identifier)
        if channel == "email"
        else normalize_phone(raw_identifier, default_country_code=default_country_code)
    )

    auth_rate_limiter.check(f"otp_req:{channel}:{client_ip}")
    auth_rate_limiter.check(f"otp_req:{channel}:{identifier}")

    now = datetime.now(UTC)
    latest = db.scalar(
        select(OtpChallenge)
        .where(
            OtpChallenge.channel == channel,
            OtpChallenge.purpose == purpose,
            OtpChallenge.identifier == identifier,
            OtpChallenge.consumed_at.is_(None),
            OtpChallenge.invalidated_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc())
        .limit(1)
    )
    if latest is not None:
        elapsed = (now - _as_utc(latest.created_at)).total_seconds()
        if elapsed < settings.otp_resend_cooldown_seconds:
            remaining = max(1, int(settings.otp_resend_cooldown_seconds - elapsed))
            raise ArthaError(
                code="OTP_RESEND_COOLDOWN",
                message=f"Please wait {remaining} seconds before requesting another code.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )

    # Invalidate any older unconsumed challenges for this identifier and purpose
    db.execute(
        update(OtpChallenge)
        .where(
            OtpChallenge.channel == channel,
            OtpChallenge.purpose == purpose,
            OtpChallenge.identifier == identifier,
            OtpChallenge.consumed_at.is_(None),
            OtpChallenge.invalidated_at.is_(None),
        )
        .values(invalidated_at=now)
    )

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = OtpChallenge(
        channel=channel,
        purpose=purpose,
        identifier=identifier,
        otp_hash=_hash_otp(
            channel=channel, purpose=purpose, identifier=identifier, otp_code=otp_code
        ),
        expires_at=now + timedelta(seconds=settings.otp_ttl_seconds),
        attempts=0,
        max_attempts=settings.otp_max_attempts,
        request_ip=client_ip,
    )
    db.add(challenge)
    db.flush()

    if channel == "email":
        get_email_provider().send_otp(
            email=identifier, otp_code=otp_code, ttl_seconds=settings.otp_ttl_seconds
        )
    else:
        get_sms_provider().send_otp(
            phone=identifier, otp_code=otp_code, ttl_seconds=settings.otp_ttl_seconds
        )

    record_audit_event(
        db,
        actor_id=None,
        action=f"auth.otp_{channel}_requested",
        resource_type="otp_challenge",
        resource_id=str(challenge.id),
        metadata={"channel": channel},
    )
    db.commit()

    # Neutral response prevents account enumeration
    return {
        "status": "otp_sent",
        "message": "If the identifier is valid, a verification code has been sent.",
        "expires_in_seconds": settings.otp_ttl_seconds,
        "cooldown_seconds": settings.otp_resend_cooldown_seconds,
    }


def verify_otp(
    db: Session,
    *,
    channel: str,
    raw_identifier: str,
    otp_code: str,
    client_ip: str,
    purpose: str = "login",
    default_country_code: str = "+91",
) -> TokenResponse:
    """Verify a 6-digit OTP atomically using constant-time HMAC comparison and issue a session."""
    identifier = (
        normalize_email(raw_identifier)
        if channel == "email"
        else normalize_phone(raw_identifier, default_country_code=default_country_code)
    )

    auth_rate_limiter.check(f"otp_verify:{channel}:{client_ip}")
    auth_rate_limiter.check(f"otp_verify:{channel}:{identifier}")

    challenge = db.scalar(
        select(OtpChallenge)
        .where(
            OtpChallenge.channel == channel,
            OtpChallenge.purpose == purpose,
            OtpChallenge.identifier == identifier,
            OtpChallenge.invalidated_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc())
        .limit(1)
    )

    if challenge is None or challenge.consumed_at is not None:
        record_audit_event(
            db,
            actor_id=None,
            action=f"auth.otp_{channel}_failed",
            resource_type="otp_challenge",
            metadata={"reason": "missing_or_consumed", "purpose": purpose},
        )
        db.commit()
        raise ArthaError(
            code="INVALID_OTP",
            message="The verification code is invalid or has already been used.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    now = datetime.now(UTC)
    if _as_utc(challenge.expires_at) <= now:
        record_audit_event(
            db,
            actor_id=None,
            action=f"auth.otp_{channel}_failed",
            resource_type="otp_challenge",
            resource_id=str(challenge.id),
            metadata={"reason": "expired", "purpose": purpose},
        )
        db.commit()
        raise ArthaError(
            code="OTP_EXPIRED",
            message="The verification code has expired. Please request a new code.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if challenge.attempts >= challenge.max_attempts:
        raise ArthaError(
            code="OTP_MAX_ATTEMPTS",
            message="Too many failed verification attempts. Request a new code.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    expected_hash = _hash_otp(
        channel=channel, purpose=purpose, identifier=identifier, otp_code=otp_code.strip()
    )
    if not hmac.compare_digest(challenge.otp_hash, expected_hash):
        inc_res = db.execute(
            update(OtpChallenge)
            .where(
                OtpChallenge.id == challenge.id,
                OtpChallenge.consumed_at.is_(None),
                OtpChallenge.invalidated_at.is_(None),
                OtpChallenge.attempts < OtpChallenge.max_attempts,
            )
            .values(attempts=OtpChallenge.attempts + 1)
            .execution_options(synchronize_session=False)
        )
        db.flush()
        db.refresh(challenge)
        record_audit_event(
            db,
            actor_id=None,
            action=f"auth.otp_{channel}_failed",
            resource_type="otp_challenge",
            resource_id=str(challenge.id),
            metadata={"reason": "mismatch", "attempts": challenge.attempts, "purpose": purpose},
        )
        db.commit()
        if (inc_res.rowcount or 0) == 0 or challenge.attempts >= challenge.max_attempts:
            raise ArthaError(
                code="OTP_MAX_ATTEMPTS",
                message="Too many failed verification attempts. Request a new code.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        raise ArthaError(
            code="INVALID_OTP",
            message="The verification code is invalid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Atomic single-use consumption prevents concurrent replay & enforces expiry + attempt bounds
    consume_res = db.execute(
        update(OtpChallenge)
        .where(
            OtpChallenge.id == challenge.id,
            OtpChallenge.consumed_at.is_(None),
            OtpChallenge.invalidated_at.is_(None),
            OtpChallenge.attempts < OtpChallenge.max_attempts,
            OtpChallenge.expires_at > now,
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    if (consume_res.rowcount or 0) != 1:
        db.rollback()
        raise ArthaError(
            code="INVALID_OTP",
            message="The verification code has already been used or expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = db.scalar(
        select(User).where(
            User.email == identifier if channel == "email" else User.phone == identifier
        )
    )
    if user is None:
        user = User(
            email=identifier if channel == "email" else None,
            phone=identifier if channel == "phone" else None,
            password_hash=None,
            role="customer",
            status="active",
            email_verified=(channel == "email"),
            phone_verified=(channel == "phone"),
            preferences={},
        )
        db.add(user)
        db.flush()
    else:
        if user.status != "active":
            db.commit()
            raise ArthaError(
                code="ACCOUNT_DISABLED",
                message="This account is currently disabled.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if channel == "email":
            user.email_verified = True
        else:
            user.phone_verified = True

    tokens, _ = _issue_session_tokens(db, user=user)
    record_audit_event(
        db,
        actor_id=user.id,
        action=f"auth.otp_{channel}_verified",
        resource_type="user",
        resource_id=str(user.id),
        metadata={"channel": channel},
    )
    db.commit()
    return tokens
