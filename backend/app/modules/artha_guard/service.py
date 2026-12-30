"""Business logic for ARTHA GUARD identity, session rotation, and account lifecycle."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.models import RefreshToken, User, UserAuthConsent
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.schemas import (
    AccountSetupRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
)
from app.modules.artha_guard.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _issue_session_tokens(
    db: Session,
    *,
    user: User,
    family_id: uuid.UUID | None = None,
    amr: list[str] | None = None,
    mfa_verified: bool = False,
    mfa_level: str | None = None,
    mfa_enrollment_required: bool = False,
    auth_time: int | None = None,
    device_name: str | None = None,
    platform: str | None = None,
) -> tuple[TokenResponse, RefreshToken]:
    settings = get_settings()
    raw_refresh = generate_refresh_token()
    token_family = family_id or uuid.uuid4()
    now_dt = datetime.now(UTC)
    expires_at = now_dt + timedelta(days=settings.refresh_token_expire_days)

    resolved_amr = list(amr) if amr is not None else ["pwd"]
    if mfa_level is not None:
        resolved_level = mfa_level
    elif mfa_verified:
        resolved_level = "recovery" if "recovery_code" in resolved_amr else "strong"
    else:
        resolved_level = "none"
    resolved_auth_time = int(auth_time if auth_time is not None else now_dt.timestamp())

    refresh_record = RefreshToken(
        user_id=user.id,
        token_family_id=token_family,
        token_hash=hash_refresh_token(raw_refresh),
        expires_at=expires_at,
        amr=resolved_amr,
        mfa_verified=bool(mfa_verified),
        mfa_level=resolved_level,
        auth_time=resolved_auth_time,
        device_name=device_name,
        platform=platform,
        last_used_at=now_dt,
    )
    db.add(refresh_record)
    db.flush()

    access_token, expires_in = create_access_token(
        user_id=user.id,
        role=user.role,
        amr=resolved_amr,
        mfa_verified=bool(mfa_verified),
        mfa_level=resolved_level,
        mfa_enrollment_required=mfa_enrollment_required,
        auth_time=resolved_auth_time,
    )
    return (
        TokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=expires_in,
        ),
        refresh_record,
    )


def promote_enrollment_sessions_after_mfa_setup(
    db: Session,
    *,
    user_id: uuid.UUID,
    factor_amr: str,
) -> None:
    """Promote unverified enrollment-only sessions to strong MFA after real factor proof.

    Recovery sessions (mfa_level='recovery', mfa_verified=True) are never touched.
    """
    active_unverified = db.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.mfa_verified.is_(False),
            RefreshToken.mfa_level == "none",
        )
    ).all()
    for rt in active_unverified:
        existing_amr = list(rt.amr or ["pwd"])
        if factor_amr not in existing_amr:
            existing_amr.append(factor_amr)
        rt.amr = existing_amr
        rt.mfa_verified = True
        rt.mfa_level = "strong"


def register_user(db: Session, payload: RegisterRequest) -> User:
    """Register a new customer account with Argon2id password hashing."""
    filters = []
    if payload.email:
        filters.append(User.email == payload.email)
    if payload.phone:
        filters.append(User.phone == payload.phone)

    existing = db.scalar(select(User).where(or_(*filters)))
    if existing is not None:
        raise ArthaError(
            code="ACCOUNT_EXISTS",
            message="An account with these details already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    user = User(
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        role="customer",
        status="active",
        preferences={},
    )
    db.add(user)
    db.flush()

    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.register",
        resource_type="user",
        resource_id=str(user.id),
        metadata={"role": user.role},
    )
    db.commit()
    db.refresh(user)
    return user


def verify_password_credentials(db: Session, payload: LoginRequest) -> User:
    """Verify email/phone + password credentials and active status, returning User."""
    identifier = payload.identifier.strip()
    lowered = identifier.lower()
    user = db.scalar(
        select(User).where(or_(User.email == lowered, User.phone == identifier))
    )

    if (
        user is None
        or user.password_hash is None
        or not verify_password(payload.password, user.password_hash)
    ):
        record_audit_event(
            db,
            actor_id=user.id if user else None,
            action="auth.login_failed",
            resource_type="session",
            metadata={"reason": "invalid_credentials"},
        )
        db.commit()
        raise ArthaError(
            code="INVALID_CREDENTIALS",
            message="Invalid credentials.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if user.status != "active":
        record_audit_event(
            db,
            actor_id=user.id,
            action="auth.login_failed",
            resource_type="session",
            metadata={"reason": "account_inactive", "status": user.status},
        )
        db.commit()
        raise ArthaError(
            code="ACCOUNT_INACTIVE",
            message="This account is not active.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return user


def authenticate_user(db: Session, payload: LoginRequest) -> TokenResponse:
    """Authenticate user credentials and issue access + refresh tokens."""
    user = verify_password_credentials(db, payload)
    tokens, refresh_record = _issue_session_tokens(db, user=user)
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.login_success",
        resource_type="session",
        resource_id=str(refresh_record.token_family_id),
    )
    db.commit()
    return tokens


def rotate_refresh_token(db: Session, raw_refresh_token: str) -> TokenResponse:
    """Rotate refresh token and revoke entire token family if reuse is detected."""
    token_hash = hash_refresh_token(raw_refresh_token)
    existing = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if existing is None:
        raise ArthaError(
            code="INVALID_REFRESH_TOKEN",
            message="The refresh token is invalid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    now = datetime.now(UTC)
    if existing.revoked_at is not None:
        # Token replay detected: revoke all tokens in this family immediately.
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_family_id == existing.token_family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now, revoke_reason="reuse_detected")
        )
        record_audit_event(
            db,
            actor_id=existing.user_id,
            action="auth.refresh_token_reuse_detected",
            resource_type="session",
            resource_id=str(existing.token_family_id),
        )
        db.commit()
        raise ArthaError(
            code="TOKEN_REUSE_DETECTED",
            message="Session revoked due to refresh token reuse.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if _as_utc(existing.expires_at) <= now:
        existing.revoked_at = now
        existing.revoke_reason = "expired"
        db.commit()
        raise ArthaError(
            code="REFRESH_TOKEN_EXPIRED",
            message="The refresh token has expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = db.get(User, existing.user_id)
    if user is None or user.status != "active":
        raise ArthaError(
            code="ACCOUNT_INACTIVE",
            message="This account is not active.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    from app.modules.artha_guard.mfa_service import PRIVILEGED_ROLES, user_has_mfa_enrolled

    settings = get_settings()
    has_mfa = user_has_mfa_enrolled(db, user.id)
    enrollment_req = (
        settings.enforce_privileged_mfa
        and user.role in PRIVILEGED_ROLES
        and not has_mfa
    )
    # Refreshing a token must NEVER independently elevate authentication assurance.
    preserved_amr = list(existing.amr or ["pwd"])
    preserved_auth_time = (
        int(existing.auth_time)
        if existing.auth_time and existing.auth_time > 0
        else int(_as_utc(existing.created_at).timestamp())
    )
    if enrollment_req:
        eff_verified = False
        eff_level = "none"
    else:
        eff_verified = bool(existing.mfa_verified)
        eff_level = str(existing.mfa_level or "none")
        if not eff_verified:
            eff_level = "none"
        elif eff_level not in {"strong", "recovery"}:
            eff_level = "recovery" if "recovery_code" in preserved_amr else "strong"

    tokens, new_record = _issue_session_tokens(
        db,
        user=user,
        family_id=existing.token_family_id,
        amr=preserved_amr,
        mfa_verified=eff_verified,
        mfa_level=eff_level,
        mfa_enrollment_required=enrollment_req,
        auth_time=preserved_auth_time,
        device_name=existing.device_name,
        platform=existing.platform,
    )
    existing.revoked_at = now
    existing.revoke_reason = "rotated"
    existing.last_used_at = now
    existing.replaced_by_token_id = new_record.id
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.refresh",
        resource_type="session",
        resource_id=str(existing.token_family_id),
    )
    db.commit()
    return tokens


def logout_session(db: Session, raw_refresh_token: str) -> None:
    """Revoke the active refresh token family on logout."""
    token_hash = hash_refresh_token(raw_refresh_token)
    existing = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if existing is None:
        return

    now = datetime.now(UTC)
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_family_id == existing.token_family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoke_reason="logout")
    )
    record_audit_event(
        db,
        actor_id=existing.user_id,
        action="auth.logout",
        resource_type="session",
        resource_id=str(existing.token_family_id),
    )
    db.commit()


def update_user_profile(db: Session, user: User, payload: UpdateProfileRequest) -> User:
    """Update permitted profile fields for the authenticated user."""
    updated_fields: list[str] = []
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()
        updated_fields.append("display_name")
    if payload.preferences is not None:
        user.preferences = {**user.preferences, **payload.preferences}
        updated_fields.append("preferences")

    record_audit_event(
        db,
        actor_id=user.id,
        action="user.profile_updated",
        resource_type="user",
        resource_id=str(user.id),
        metadata={"fields": updated_fields},
    )
    db.commit()
    db.refresh(user)
    return user


def request_account_deletion(db: Session, user: User) -> None:
    """Mark account for deletion and revoke all active refresh sessions."""
    now = datetime.now(UTC)
    user.status = "deletion_requested"
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="user.deletion_requested",
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()


def complete_onboarding(db: Session, user: User) -> User:
    """Record onboarding completion timestamp for the authenticated user."""
    if user.onboarding_completed_at is None:
        user.onboarding_completed_at = datetime.now(UTC)
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.onboarding_completed",
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()
    db.refresh(user)
    return user


def complete_account_setup(
    db: Session,
    *,
    user: User,
    payload: AccountSetupRequest,
    client_ip: str | None = None,
) -> User:
    """Save initial profile, terms consent version/timestamp, and security preferences."""
    if not payload.accept_terms:
        raise ArthaError(
            code="TERMS_ACCEPTANCE_REQUIRED",
            message="You must accept the ARTHA Privacy Policy and Terms to continue.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    now = datetime.now(UTC)
    user.display_name = payload.display_name.strip()
    user.terms_accepted_version = payload.terms_version
    user.terms_accepted_at = now
    if user.onboarding_completed_at is None:
        user.onboarding_completed_at = now
    user.preferences = {
        **user.preferences,
        "security_alerts_enabled": payload.security_alerts_enabled,
        "biometric_unlock_preferred": payload.biometric_unlock_preferred,
    }

    db.add(
        UserAuthConsent(
            user_id=user.id,
            consent_type="privacy_and_terms",
            version=payload.terms_version,
            accepted_at=now,
            ip_address=client_ip,
        )
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.account_setup_completed",
        resource_type="user",
        resource_id=str(user.id),
        metadata={"terms_version": payload.terms_version},
    )
    db.commit()
    db.refresh(user)
    return user


def list_user_sessions(db: Session, user: User) -> list[RefreshToken]:
    """List refresh token sessions for the authenticated user."""
    return list(
        db.scalars(
            select(RefreshToken)
            .where(RefreshToken.user_id == user.id)
            .order_by(RefreshToken.created_at.desc())
        ).all()
    )


def revoke_user_sessions(
    db: Session,
    *,
    user: User,
    token_family_id: uuid.UUID | None = None,
    revoke_all: bool = False,
) -> int:
    """Revoke one session family or all active sessions owned by the user."""
    now = datetime.now(UTC)
    stmt = update(RefreshToken).where(
        RefreshToken.user_id == user.id,
        RefreshToken.revoked_at.is_(None),
    )
    if not revoke_all:
        if token_family_id is None:
            raise ArthaError(
                code="SESSION_ID_REQUIRED",
                message="Specify token_family_id or set revoke_all=true.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        stmt = stmt.where(RefreshToken.token_family_id == token_family_id)

    res = db.execute(stmt.values(revoked_at=now, revoke_reason="user_revoked"))
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.sessions_revoked",
        resource_type="session",
        resource_id=str(token_family_id) if token_family_id else "all",
        metadata={"revoke_all": revoke_all, "count": res.rowcount or 0},
    )
    db.commit()
    return int(res.rowcount or 0)


def revoke_session_by_id(
    db: Session,
    *,
    user: User,
    session_id: uuid.UUID,
) -> int:
    """Revoke a specific session (by token ID or family ID) owned by the authenticated user."""
    target = db.scalar(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id,
            or_(
                RefreshToken.id == session_id,
                RefreshToken.token_family_id == session_id,
            ),
        )
    )
    if target is None:
        raise ArthaError(
            code="SESSION_NOT_FOUND",
            message="Session not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    now = datetime.now(UTC)
    res = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.token_family_id == target.token_family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoke_reason="remote_revoked")
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.session_remote_revoked",
        resource_type="session",
        resource_id=str(target.token_family_id),
        metadata={"session_id": str(session_id), "count": res.rowcount or 0},
    )
    db.commit()
    return int(res.rowcount or 0)
