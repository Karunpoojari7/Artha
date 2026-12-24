"""Role-based MFA policy evaluation and single-use MFA challenge verification."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import jwt
from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import AuthSecurityEvent, User, UserPasskey, UserTotpFactor
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.recovery_service import consume_recovery_code
from app.modules.artha_guard.schemas import TokenResponse
from app.modules.artha_guard.security import (
    create_mfa_challenge_token,
    decode_mfa_challenge_token,
)
from app.modules.artha_guard.service import _issue_session_tokens
from app.modules.artha_guard.totp_service import verify_totp_for_user
from app.modules.artha_guard.webauthn_service import challenge_store

PRIVILEGED_ROLES = frozenset({"analyst", "admin"})
_MFA_CHALLENGE_TTL_SECONDS = 300


@dataclass
class MfaChallengeResult:
    mfa_required: bool
    mfa_challenge_token: str
    available_methods: list[str]
    expires_in: int


def user_has_totp(db: Session, user_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(UserTotpFactor.id).where(
                UserTotpFactor.user_id == user_id, UserTotpFactor.is_enabled.is_(True)
            )
        )
        is not None
    )


def user_has_passkey(db: Session, user_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(func.count(UserPasskey.id)).where(
                UserPasskey.user_id == user_id, UserPasskey.revoked_at.is_(None)
            )
        )
        or 0
    ) > 0


def user_has_mfa_enrolled(db: Session, user_id: uuid.UUID) -> bool:
    return user_has_totp(db, user_id) or user_has_passkey(db, user_id)


def evaluate_login_mfa(
    db: Session,
    *,
    user: User,
    auth_method: str,
    mfa_satisfied: bool = False,
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> TokenResponse | MfaChallengeResult:
    """Enforce role-based MFA policy after primary authentication succeeds."""
    settings = get_settings()
    if mfa_satisfied:
        tokens, refresh_record = _issue_session_tokens(
            db,
            user=user,
            amr=[auth_method, "uv"],
            mfa_verified=True,
            mfa_enrollment_required=False,
        )
        record_audit_event(
            db,
            actor_id=user.id,
            action="auth.login_success",
            resource_type="session",
            resource_id=str(refresh_record.token_family_id),
        )
        db.commit()
        return tokens

    has_totp = user_has_totp(db, user.id)
    has_pk = user_has_passkey(db, user.id)
    has_mfa = has_totp or has_pk

    # If user has MFA enrolled, password/Google login requires an MFA challenge
    if has_mfa:
        available: list[str] = []
        if has_totp:
            available.append("totp")
        if has_pk:
            available.append("passkey")
        available.append("recovery_code")

        chal_token, jti, expires_in = create_mfa_challenge_token(
            user_id=user.id,
            role=user.role,
            amr=[auth_method],
            ttl_seconds=_MFA_CHALLENGE_TTL_SECONDS,
        )
        challenge_store.store(
            f"mfa:{jti}",
            {"user_id": str(user.id), "amr": [auth_method]},
            ttl_seconds=_MFA_CHALLENGE_TTL_SECONDS,
        )
        db.add(
            AuthSecurityEvent(
                user_id=user.id,
                event_type="mfa_challenge_issued",
                outcome="pending",
                auth_method=auth_method,
                ip_address=client_ip,
                user_agent=(user_agent or "")[:256] or None,
                details={"available_methods": available},
            )
        )
        db.commit()
        return MfaChallengeResult(
            mfa_required=True,
            mfa_challenge_token=chal_token,
            available_methods=available,
            expires_in=expires_in,
        )

    # Unenrolled privileged user -> restricted enrollment-only session
    if user.role in PRIVILEGED_ROLES and settings.enforce_privileged_mfa:
        tokens, refresh_record = _issue_session_tokens(
            db,
            user=user,
            amr=[auth_method],
            mfa_verified=False,
            mfa_enrollment_required=True,
        )
        db.add(
            AuthSecurityEvent(
                user_id=user.id,
                event_type="privileged_mfa_enrollment_required",
                outcome="restricted",
                auth_method=auth_method,
                ip_address=client_ip,
                user_agent=(user_agent or "")[:256] or None,
            )
        )
        record_audit_event(
            db,
            actor_id=user.id,
            action="auth.login_success",
            resource_type="session",
            resource_id=str(refresh_record.token_family_id),
        )
        db.commit()
        return tokens

    # Normal customer without MFA -> standard compatible session
    tokens, refresh_record = _issue_session_tokens(
        db,
        user=user,
        amr=[auth_method],
        mfa_verified=False,
        mfa_enrollment_required=False,
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.login_success",
        resource_type="session",
        resource_id=str(refresh_record.token_family_id),
    )
    db.commit()
    return tokens


def complete_mfa_challenge(
    db: Session,
    *,
    mfa_challenge_token: str,
    totp_code: str | None = None,
    recovery_code: str | None = None,
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> TokenResponse:
    """Validate single-use MFA challenge token + TOTP/recovery factor and issue full session."""
    auth_rate_limiter.check(f"mfa_verify:ip:{client_ip}")
    try:
        claims = decode_mfa_challenge_token(mfa_challenge_token)
        user_id = uuid.UUID(str(claims["sub"]))
        jti = str(claims["jti"])
        initial_amr = [str(x) for x in (claims.get("amr") or ["pwd"])]  # type: ignore[union-attr]
    except (jwt.PyJWTError, ValueError):
        db.add(
            AuthSecurityEvent(
                user_id=None,
                event_type="mfa_challenge_invalid_or_expired",
                outcome="failure",
                auth_method="mfa_challenge",
                ip_address=client_ip,
                user_agent=(user_agent or "")[:256] or None,
            )
        )
        db.commit()
        raise ArthaError(
            code="MFA_CHALLENGE_INVALID",
            message="Invalid or expired MFA challenge token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from None

    consumed = challenge_store.consume(f"mfa:{jti}")
    if consumed is None or consumed.get("user_id") != str(user_id):
        db.add(
            AuthSecurityEvent(
                user_id=user_id,
                event_type="mfa_challenge_replayed_or_expired",
                outcome="blocked",
                auth_method="mfa_challenge",
                ip_address=client_ip,
                user_agent=(user_agent or "")[:256] or None,
            )
        )
        db.commit()
        raise ArthaError(
            code="MFA_CHALLENGE_INVALID",
            message="MFA challenge has already been used or expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = db.get(User, user_id)
    if user is None or user.status != "active":
        raise ArthaError(
            code="ACCOUNT_DISABLED",
            message="This account is currently disabled.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if totp_code:
        verify_totp_for_user(
            db, user=user, code=totp_code, client_ip=client_ip, user_agent=user_agent
        )
        mfa_method = "totp"
    elif recovery_code:
        consume_recovery_code(
            db, user=user, raw_code=recovery_code, client_ip=client_ip, user_agent=user_agent
        )
        mfa_method = "recovery_code"
    else:
        raise ArthaError(
            code="MFA_FACTOR_REQUIRED",
            message="Provide a 6-digit authenticator code or recovery code.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    tokens, _ = _issue_session_tokens(
        db,
        user=user,
        amr=[*initial_amr, mfa_method],
        mfa_verified=True,
        mfa_enrollment_required=False,
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.mfa_challenge_completed",
        resource_type="user",
        resource_id=str(user.id),
        metadata={"mfa_method": mfa_method},
    )
    db.commit()
    return tokens
