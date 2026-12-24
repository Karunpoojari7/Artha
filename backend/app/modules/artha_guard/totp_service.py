"""RFC 6238 TOTP Authenticator service with AES-256-GCM encryption and replay protection."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import time
import uuid
from datetime import UTC, datetime

import pyotp
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import AuthSecurityEvent, RefreshToken, User, UserRecoveryCode, UserTotpFactor
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.security import verify_password
from app.modules.artha_guard.service import promote_enrollment_sessions_after_mfa_setup

logger = logging.getLogger("artha.guard.totp")

_TOTP_PERIOD_SECONDS = 30
_TOTP_VALID_WINDOW = 1


def _derive_totp_aes_key() -> bytes:
    settings = get_settings()
    raw_key = settings.totp_encryption_key.get_secret_value().strip()
    if len(raw_key) < 32:
        raise ArthaError(
            code="TOTP_KEY_INVALID",
            message="TOTP encryption key is not properly configured.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    if settings.env in {"staging", "production"} and "CHANGE_ME" in raw_key:
        raise ArthaError(
            code="TOTP_KEY_INVALID",
            message="TOTP encryption key must be configured in staging/production.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return hashlib.sha256(b"artha-totp-aes-256-gcm:" + raw_key.encode("utf-8")).digest()


def encrypt_totp_secret(secret: str, *, user_id: uuid.UUID) -> str:
    """Encrypt a base32 TOTP secret using AES-256-GCM bound to user_id."""
    key = _derive_totp_aes_key()
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, secret.encode("utf-8"), user_id.bytes)
    n_b64 = base64.urlsafe_b64encode(nonce).decode("ascii")
    c_b64 = base64.urlsafe_b64encode(ct).decode("ascii")
    return f"v1:{n_b64}:{c_b64}"


def decrypt_totp_secret(encrypted: str, *, user_id: uuid.UUID) -> str:
    """Decrypt an AES-256-GCM TOTP secret; reject tampering or wrong key."""
    parts = encrypted.split(":", 2)
    if len(parts) != 3 or parts[0] != "v1":
        raise ArthaError(
            code="TOTP_DECRYPTION_FAILED",
            message="Unable to read authenticator configuration.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    key = _derive_totp_aes_key()
    try:
        nonce = base64.urlsafe_b64decode(parts[1].encode("ascii"))
        ct = base64.urlsafe_b64decode(parts[2].encode("ascii"))
        plain = AESGCM(key).decrypt(nonce, ct, user_id.bytes)
        return plain.decode("utf-8")
    except (InvalidTag, ValueError):
        logger.error("TOTP secret decryption failed (key mismatch or tampered ciphertext).")
        raise ArthaError(
            code="TOTP_DECRYPTION_FAILED",
            message="Unable to decrypt authenticator configuration.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from None


def _record_security_event(
    db: Session,
    *,
    user_id: uuid.UUID,
    event_type: str,
    outcome: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
    details: dict[str, object] | None = None,
) -> None:
    db.add(
        AuthSecurityEvent(
            user_id=user_id,
            event_type=event_type,
            outcome=outcome,
            auth_method="totp",
            ip_address=ip_address,
            user_agent=(user_agent or "")[:256] or None,
            details=details or {},
        )
    )


def _match_totp_step(secret: str, code: str, *, at_timestamp: int | None = None) -> int | None:
    """Validate 6-digit RFC 6238 code across +/-1 30s window using constant-time compare."""
    cleaned = code.strip()
    if len(cleaned) != 6 or not cleaned.isdigit():
        return None
    now_ts = int(at_timestamp if at_timestamp is not None else time.time())
    current_step = now_ts // _TOTP_PERIOD_SECONDS
    totp = pyotp.TOTP(secret, interval=_TOTP_PERIOD_SECONDS)
    for offset in range(-_TOTP_VALID_WINDOW, _TOTP_VALID_WINDOW + 1):
        step = current_step + offset
        if step < 0:
            continue
        expected = totp.at(step * _TOTP_PERIOD_SECONDS)
        if hmac.compare_digest(expected, cleaned):
            return step
    return None


def get_totp_status(db: Session, *, user: User) -> dict[str, object]:
    factor = db.scalar(select(UserTotpFactor).where(UserTotpFactor.user_id == user.id))
    return {
        "enabled": bool(factor is not None and factor.is_enabled),
        "verified_at": factor.verified_at if factor is not None and factor.is_enabled else None,
        "created_at": factor.created_at if factor is not None else None,
    }


def start_totp_enrollment(
    db: Session,
    *,
    user: User,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> dict[str, str]:
    """Generate and encrypt a new TOTP secret, returning QR URI and manual key once."""
    settings = get_settings()
    auth_rate_limiter.check(f"totp_enroll_start:{user.id}")

    existing = db.scalar(select(UserTotpFactor).where(UserTotpFactor.user_id == user.id))
    if existing is not None and existing.is_enabled:
        raise ArthaError(
            code="TOTP_ALREADY_ENABLED",
            message="Authenticator MFA is already enabled. Use reset or disable first.",
            status_code=status.HTTP_409_CONFLICT,
        )

    secret = pyotp.random_base32()
    encrypted = encrypt_totp_secret(secret, user_id=user.id)

    if existing is None:
        factor = UserTotpFactor(
            user_id=user.id,
            encrypted_secret=encrypted,
            key_id="totp-v1",
            is_enabled=False,
            last_used_step=None,
            verified_at=None,
            disabled_at=None,
        )
        db.add(factor)
    else:
        existing.encrypted_secret = encrypted
        existing.key_id = "totp-v1"
        existing.is_enabled = False
        existing.last_used_step = None
        existing.verified_at = None
        existing.disabled_at = None

    _record_security_event(
        db,
        user_id=user.id,
        event_type="totp_enrollment_started",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
    )
    db.commit()

    account_label = user.email or user.phone or str(user.id)
    provisioning_uri = pyotp.TOTP(secret, interval=_TOTP_PERIOD_SECONDS).provisioning_uri(
        name=account_label,
        issuer_name=settings.totp_issuer_name,
    )
    return {
        "manual_entry_key": secret,
        "provisioning_uri": provisioning_uri,
        "issuer": settings.totp_issuer_name,
        "account_name": account_label,
    }


def confirm_totp_enrollment(
    db: Session,
    *,
    user: User,
    code: str,
    client_ip: str | None = None,
    user_agent: str | None = None,
    at_timestamp: int | None = None,
) -> dict[str, object]:
    """Confirm TOTP enrollment by verifying a 6-digit code and enabling the factor."""
    auth_rate_limiter.check(f"totp_enroll_confirm:{user.id}")

    factor = db.scalar(select(UserTotpFactor).where(UserTotpFactor.user_id == user.id))
    if factor is None:
        raise ArthaError(
            code="TOTP_NOT_ENROLLED",
            message="Start authenticator enrollment before confirming.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if factor.is_enabled:
        raise ArthaError(
            code="TOTP_ALREADY_ENABLED",
            message="Authenticator MFA is already enabled.",
            status_code=status.HTTP_409_CONFLICT,
        )

    secret = decrypt_totp_secret(factor.encrypted_secret, user_id=user.id)
    matched_step = _match_totp_step(secret, code, at_timestamp=at_timestamp)
    if matched_step is None:
        _record_security_event(
            db,
            user_id=user.id,
            event_type="totp_enrollment_failed",
            outcome="failure",
            ip_address=client_ip,
            user_agent=user_agent,
        )
        db.commit()
        raise ArthaError(
            code="INVALID_TOTP_CODE",
            message="Invalid or expired authenticator code.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    now = datetime.now(UTC)
    factor.is_enabled = True
    factor.verified_at = now
    factor.disabled_at = None
    factor.last_used_step = matched_step

    _record_security_event(
        db,
        user_id=user.id,
        event_type="totp_enabled",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.totp_enabled",
        resource_type="user_totp_factor",
        resource_id=str(factor.id),
    )
    promote_enrollment_sessions_after_mfa_setup(db, user_id=user.id, factor_amr="totp")
    db.commit()
    return {"enabled": True, "verified_at": now}


def verify_totp_for_user(
    db: Session,
    *,
    user: User,
    code: str,
    client_ip: str = "unknown",
    user_agent: str | None = None,
    at_timestamp: int | None = None,
) -> bool:
    """Verify an enabled TOTP code with atomic last_used_step replay prevention."""
    auth_rate_limiter.check(f"totp_verify:user:{user.id}")
    auth_rate_limiter.check(f"totp_verify:ip:{client_ip}")

    factor = db.scalar(select(UserTotpFactor).where(UserTotpFactor.user_id == user.id))
    if factor is None or not factor.is_enabled:
        raise ArthaError(
            code="TOTP_NOT_ENABLED",
            message="Authenticator MFA is not enabled for this account.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    secret = decrypt_totp_secret(factor.encrypted_secret, user_id=user.id)
    matched_step = _match_totp_step(secret, code, at_timestamp=at_timestamp)
    if matched_step is None:
        _record_security_event(
            db,
            user_id=user.id,
            event_type="totp_verify_failed",
            outcome="failure",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"reason": "invalid_or_expired_code"},
        )
        db.commit()
        raise ArthaError(
            code="INVALID_TOTP_CODE",
            message="Invalid or expired authenticator code.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Atomic single-use time-step update prevents concurrent & sequential replay
    res = db.execute(
        update(UserTotpFactor)
        .where(
            UserTotpFactor.id == factor.id,
            UserTotpFactor.is_enabled.is_(True),
            or_(
                UserTotpFactor.last_used_step.is_(None),
                UserTotpFactor.last_used_step < matched_step,
            ),
        )
        .values(last_used_step=matched_step)
        .execution_options(synchronize_session=False)
    )
    if (res.rowcount or 0) != 1:
        _record_security_event(
            db,
            user_id=user.id,
            event_type="totp_replay_blocked",
            outcome="blocked",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"step": matched_step},
        )
        db.commit()
        raise ArthaError(
            code="TOTP_CODE_REUSED",
            message="This authenticator code has already been used. Wait for the next code.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    _record_security_event(
        db,
        user_id=user.id,
        event_type="totp_verified",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
    )
    db.commit()
    return True


def _require_reauthentication(
    db: Session,
    *,
    user: User,
    current_password: str | None,
    totp_code: str | None,
    client_ip: str,
    user_agent: str | None,
) -> None:
    if current_password:
        if user.password_hash and verify_password(current_password, user.password_hash):
            return
        raise ArthaError(
            code="REAUTHENTICATION_FAILED",
            message="Current password verification failed.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if totp_code:
        verify_totp_for_user(
            db,
            user=user,
            code=totp_code,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        return
    raise ArthaError(
        code="REAUTHENTICATION_REQUIRED",
        message="Provide your current password or authenticator code to continue.",
        status_code=status.HTTP_401_UNAUTHORIZED,
    )


def disable_totp_factor(
    db: Session,
    *,
    user: User,
    current_password: str | None = None,
    totp_code: str | None = None,
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> dict[str, object]:
    """Disable TOTP authenticator after verifying current password or TOTP code."""
    auth_rate_limiter.check(f"totp_manage:{user.id}")
    _require_reauthentication(
        db,
        user=user,
        current_password=current_password,
        totp_code=totp_code,
        client_ip=client_ip,
        user_agent=user_agent,
    )

    factor = db.scalar(select(UserTotpFactor).where(UserTotpFactor.user_id == user.id))
    if factor is None or not factor.is_enabled:
        raise ArthaError(
            code="TOTP_NOT_ENABLED",
            message="Authenticator MFA is not currently enabled.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    now = datetime.now(UTC)
    factor.is_enabled = False
    factor.disabled_at = now
    _record_security_event(
        db,
        user_id=user.id,
        event_type="totp_disabled",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.totp_disabled",
        resource_type="user_totp_factor",
        resource_id=str(factor.id),
    )
    db.commit()
    return {"enabled": False, "disabled_at": now}


def reset_totp_factor(
    db: Session,
    *,
    user: User,
    current_password: str | None = None,
    totp_code: str | None = None,
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> dict[str, str]:
    """Reauthenticate and rotate TOTP secret, returning fresh enrollment URI/key."""
    settings = get_settings()
    auth_rate_limiter.check(f"totp_manage:{user.id}")
    _require_reauthentication(
        db,
        user=user,
        current_password=current_password,
        totp_code=totp_code,
        client_ip=client_ip,
        user_agent=user_agent,
    )

    secret = pyotp.random_base32()
    encrypted = encrypt_totp_secret(secret, user_id=user.id)
    factor = db.scalar(select(UserTotpFactor).where(UserTotpFactor.user_id == user.id))
    if factor is None:
        factor = UserTotpFactor(
            user_id=user.id,
            encrypted_secret=encrypted,
            key_id="totp-v1",
            is_enabled=False,
        )
        db.add(factor)
    else:
        factor.encrypted_secret = encrypted
        factor.key_id = "totp-v1"
        factor.is_enabled = False
        factor.verified_at = None
        factor.last_used_step = None
        factor.disabled_at = None

    now = datetime.now(UTC)
    # Invalidate active sessions and prior recovery codes when TOTP is reset
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.execute(
        update(UserRecoveryCode)
        .where(
            UserRecoveryCode.user_id == user.id,
            UserRecoveryCode.used_at.is_(None),
            UserRecoveryCode.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    _record_security_event(
        db,
        user_id=user.id,
        event_type="totp_reset_started",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.totp_reset_started",
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()

    account_label = user.email or user.phone or str(user.id)
    provisioning_uri = pyotp.TOTP(secret, interval=_TOTP_PERIOD_SECONDS).provisioning_uri(
        name=account_label,
        issuer_name=settings.totp_issuer_name,
    )
    return {
        "manual_entry_key": secret,
        "provisioning_uri": provisioning_uri,
        "issuer": settings.totp_issuer_name,
        "account_name": account_label,
    }
