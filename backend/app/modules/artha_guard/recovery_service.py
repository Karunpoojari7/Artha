"""Secure one-time recovery codes, passkey-loss recovery, and privileged MFA recovery."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import (
    AuthSecurityEvent,
    RefreshToken,
    User,
    UserPasskey,
    UserRecoveryCode,
    UserTotpFactor,
)
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.schemas import TokenResponse
from app.modules.artha_guard.security import verify_password
from app.modules.artha_guard.service import _issue_session_tokens
from app.modules.artha_guard.totp_service import verify_totp_for_user

logger = logging.getLogger("artha.guard.recovery")

_RECOVERY_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_RECOVERY_CODE_COUNT = 10
_PRIVILEGED_ROLES = {"analyst", "admin"}


def _normalize_recovery_code(raw: str) -> str:
    return raw.strip().upper().replace("-", "").replace(" ", "")


def _format_recovery_code(compact: str) -> str:
    return f"{compact[:4]}-{compact[4:8]}-{compact[8:12]}"


def _hash_recovery_code(*, user_id: uuid.UUID, normalized_code: str) -> str:
    settings = get_settings()
    secret = settings.otp_hmac_secret.get_secret_value().encode("utf-8")
    msg = f"recovery:{user_id}:{normalized_code}".encode()
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def _record_security_event(
    db: Session,
    *,
    user_id: uuid.UUID | None,
    event_type: str,
    outcome: str,
    auth_method: str | None = "recovery_code",
    ip_address: str | None = None,
    user_agent: str | None = None,
    details: dict[str, object] | None = None,
) -> None:
    db.add(
        AuthSecurityEvent(
            user_id=user_id,
            event_type=event_type,
            outcome=outcome,
            auth_method=auth_method,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:256] or None,
            details=details or {},
        )
    )


def _notify_user_security_email(*, user: User, summary: str) -> None:
    """Send a Resend security notification if configured and user has an email."""
    settings = get_settings()
    if settings.email_provider != "resend" or not user.email:
        return
    try:
        from app.modules.artha_guard.resend_service import _run_sync, resend_service

        _run_sync(resend_service.send_security_notification(to_email=user.email, event_summary=summary))
    except ArthaError as exc:
        logger.warning("Security notification email failed (%s).", exc.code)


def _revoke_all_user_sessions(db: Session, *, user_id: uuid.UUID, now: datetime) -> int:
    res = db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return int(res.rowcount or 0)


def get_recovery_codes_status(db: Session, *, user: User) -> dict[str, object]:
    remaining = db.scalar(
        select(func.count(UserRecoveryCode.id)).where(
            UserRecoveryCode.user_id == user.id,
            UserRecoveryCode.used_at.is_(None),
            UserRecoveryCode.revoked_at.is_(None),
        )
    )
    latest = db.scalar(
        select(UserRecoveryCode)
        .where(UserRecoveryCode.user_id == user.id, UserRecoveryCode.revoked_at.is_(None))
        .order_by(UserRecoveryCode.created_at.desc())
        .limit(1)
    )
    return {
        "remaining_count": int(remaining or 0),
        "batch_id": latest.batch_id if latest else None,
        "created_at": latest.created_at if latest else None,
    }


def generate_recovery_codes(
    db: Session,
    *,
    user: User,
    require_reauth: bool = False,
    current_password: str | None = None,
    totp_code: str | None = None,
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> dict[str, object]:
    """Generate 10 single-use recovery codes, invalidating previous ones."""
    auth_rate_limiter.check(f"recovery_gen:{user.id}")

    has_existing = (
        db.scalar(
            select(func.count(UserRecoveryCode.id)).where(
                UserRecoveryCode.user_id == user.id,
                UserRecoveryCode.used_at.is_(None),
                UserRecoveryCode.revoked_at.is_(None),
            )
        )
        or 0
    ) > 0

    if require_reauth or has_existing:
        if current_password:
            if not user.password_hash or not verify_password(current_password, user.password_hash):
                raise ArthaError(
                    code="REAUTHENTICATION_FAILED",
                    message="Current password verification failed.",
                    status_code=status.HTTP_401_UNAUTHORIZED,
                )
        elif totp_code:
            verify_totp_for_user(
                db, user=user, code=totp_code, client_ip=client_ip, user_agent=user_agent
            )
        else:
            raise ArthaError(
                code="REAUTHENTICATION_REQUIRED",
                message="Provide your current password or authenticator code to regenerate recovery codes.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

    now = datetime.now(UTC)
    db.execute(
        update(UserRecoveryCode)
        .where(
            UserRecoveryCode.user_id == user.id,
            UserRecoveryCode.used_at.is_(None),
            UserRecoveryCode.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    batch_id = uuid.uuid4()
    plaintext_codes: list[str] = []
    for _ in range(_RECOVERY_CODE_COUNT):
        compact = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(12))
        formatted = _format_recovery_code(compact)
        plaintext_codes.append(formatted)
        db.add(
            UserRecoveryCode(
                user_id=user.id,
                code_hash=_hash_recovery_code(user_id=user.id, normalized_code=compact),
                batch_id=batch_id,
            )
        )

    _record_security_event(
        db,
        user_id=user.id,
        event_type="recovery_codes_generated",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
        details={"batch_id": str(batch_id), "count": _RECOVERY_CODE_COUNT},
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.recovery_codes_generated",
        resource_type="user_recovery_code",
        resource_id=str(batch_id),
    )
    db.commit()
    _notify_user_security_email(
        user=user,
        summary="New ARTHA MFA recovery codes were generated for your account.",
    )
    return {
        "batch_id": batch_id,
        "codes": plaintext_codes,
        "count": len(plaintext_codes),
    }


def consume_recovery_code(
    db: Session,
    *,
    user: User,
    raw_code: str,
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> bool:
    """Atomically consume a single-use recovery code."""
    auth_rate_limiter.check(f"recovery_verify:user:{user.id}")
    auth_rate_limiter.check(f"recovery_verify:ip:{client_ip}")

    normalized = _normalize_recovery_code(raw_code)
    if len(normalized) != 12:
        raise ArthaError(
            code="INVALID_RECOVERY_CODE",
            message="Invalid recovery code format.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    code_hash = _hash_recovery_code(user_id=user.id, normalized_code=normalized)
    now = datetime.now(UTC)
    res = db.execute(
        update(UserRecoveryCode)
        .where(
            UserRecoveryCode.user_id == user.id,
            UserRecoveryCode.code_hash == code_hash,
            UserRecoveryCode.used_at.is_(None),
            UserRecoveryCode.revoked_at.is_(None),
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if (res.rowcount or 0) != 1:
        _record_security_event(
            db,
            user_id=user.id,
            event_type="recovery_code_failed",
            outcome="failure",
            ip_address=client_ip,
            user_agent=user_agent,
        )
        db.commit()
        raise ArthaError(
            code="INVALID_RECOVERY_CODE",
            message="The recovery code is invalid or has already been used.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    _record_security_event(
        db,
        user_id=user.id,
        event_type="recovery_code_consumed",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
    )
    db.commit()
    return True


def recover_account_with_code(
    db: Session,
    *,
    identifier: str,
    password: str,
    recovery_code: str,
    revoke_lost_passkeys: bool = True,
    reset_totp: bool = False,
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> TokenResponse:
    """Recover access after passkey loss using password + single-use recovery code."""
    auth_rate_limiter.check(f"recovery_account:ip:{client_ip}")
    cleaned = identifier.strip()
    user = db.scalar(
        select(User).where(or_(User.email == cleaned.lower(), User.phone == cleaned))
    )
    if (
        user is None
        or user.status != "active"
        or user.password_hash is None
        or not verify_password(password, user.password_hash)
    ):
        _record_security_event(
            db,
            user_id=user.id if user else None,
            event_type="account_recovery_failed",
            outcome="failure",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"reason": "invalid_credentials"},
        )
        db.commit()
        raise ArthaError(
            code="INVALID_CREDENTIALS",
            message="Invalid recovery credentials.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Privileged accounts cannot wipe all MFA factors via self-service recovery
    if user.role in _PRIVILEGED_ROLES and reset_totp:
        has_totp = db.scalar(
            select(UserTotpFactor).where(
                UserTotpFactor.user_id == user.id, UserTotpFactor.is_enabled.is_(True)
            )
        )
        if has_totp is not None and revoke_lost_passkeys:
            _record_security_event(
                db,
                user_id=user.id,
                event_type="privileged_mfa_recovery_blocked",
                outcome="blocked",
                ip_address=client_ip,
                user_agent=user_agent,
            )
            db.commit()
            raise ArthaError(
                code="PRIVILEGED_MFA_RECOVERY_RESTRICTED",
                message="Privileged accounts require administrator-assisted MFA reset.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    consume_recovery_code(
        db,
        user=user,
        raw_code=recovery_code,
        client_ip=client_ip,
        user_agent=user_agent,
    )

    now = datetime.now(UTC)
    if revoke_lost_passkeys:
        db.execute(
            update(UserPasskey)
            .where(UserPasskey.user_id == user.id, UserPasskey.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    if reset_totp:
        db.execute(
            update(UserTotpFactor)
            .where(UserTotpFactor.user_id == user.id, UserTotpFactor.is_enabled.is_(True))
            .values(is_enabled=False, disabled_at=now)
        )

    revoked_sessions = _revoke_all_user_sessions(db, user_id=user.id, now=now)
    has_totp = (
        db.scalar(
            select(UserTotpFactor.id).where(
                UserTotpFactor.user_id == user.id, UserTotpFactor.is_enabled.is_(True)
            )
        )
        is not None
    )
    has_pk = (
        db.scalar(
            select(UserPasskey.id).where(
                UserPasskey.user_id == user.id, UserPasskey.revoked_at.is_(None)
            )
        )
        is not None
    )
    has_mfa = has_totp or has_pk
    settings = get_settings()
    enrollment_req = (
        settings.enforce_privileged_mfa
        and user.role in _PRIVILEGED_ROLES
        and not has_mfa
    )
    tokens, _ = _issue_session_tokens(
        db,
        user=user,
        amr=["pwd", "recovery_code"],
        mfa_verified=not enrollment_req,
        mfa_enrollment_required=enrollment_req,
    )

    _record_security_event(
        db,
        user_id=user.id,
        event_type="account_recovery_completed",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
        details={
            "revoked_passkeys": revoke_lost_passkeys,
            "reset_totp": reset_totp,
            "revoked_sessions": revoked_sessions,
        },
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.account_recovered",
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()
    _notify_user_security_email(
        user=user,
        summary="Your ARTHA account completed MFA recovery. All prior sessions were revoked.",
    )
    return tokens


def admin_reset_user_mfa(
    db: Session,
    *,
    admin_user: User,
    target_user_id: uuid.UUID,
    revoke_passkeys: bool = True,
    disable_totp: bool = True,
    revoke_recovery_codes: bool = True,
    reason: str = "Administrative MFA recovery",
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> dict[str, object]:
    """Administrator-assisted MFA reset for locked-out users (never self-approved)."""
    if admin_user.id == target_user_id:
        raise ArthaError(
            code="SELF_ADMIN_RESET_FORBIDDEN",
            message="Administrators cannot reset their own MFA via admin recovery.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    target = db.get(User, target_user_id)
    if target is None:
        raise ArthaError(
            code="USER_NOT_FOUND",
            message="Target user not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    now = datetime.now(UTC)
    if revoke_passkeys:
        db.execute(
            update(UserPasskey)
            .where(UserPasskey.user_id == target.id, UserPasskey.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    if disable_totp:
        db.execute(
            update(UserTotpFactor)
            .where(UserTotpFactor.user_id == target.id, UserTotpFactor.is_enabled.is_(True))
            .values(is_enabled=False, disabled_at=now)
        )
    if revoke_recovery_codes:
        db.execute(
            update(UserRecoveryCode)
            .where(
                UserRecoveryCode.user_id == target.id,
                UserRecoveryCode.used_at.is_(None),
                UserRecoveryCode.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    revoked_sessions = _revoke_all_user_sessions(db, user_id=target.id, now=now)
    _record_security_event(
        db,
        user_id=target.id,
        event_type="admin_mfa_reset",
        outcome="success",
        auth_method="admin",
        ip_address=client_ip,
        user_agent=user_agent,
        details={"admin_id": str(admin_user.id), "reason": reason[:160]},
    )
    record_audit_event(
        db,
        actor_id=admin_user.id,
        action="auth.admin_mfa_reset",
        resource_type="user",
        resource_id=str(target.id),
        metadata={"revoked_sessions": revoked_sessions},
    )
    db.commit()
    _notify_user_security_email(
        user=target,
        summary="An ARTHA administrator reset your MFA factors and revoked active sessions.",
    )
    return {
        "target_user_id": str(target.id),
        "revoked_sessions": revoked_sessions,
        "status": "mfa_reset",
    }
