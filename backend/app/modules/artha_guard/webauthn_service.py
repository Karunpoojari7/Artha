"""WebAuthn / FIDO2 Passkey registration, authentication, and credential management."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import threading
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import AuthSecurityEvent, User, UserPasskey
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.schemas import TokenResponse
from app.modules.artha_guard.service import (
    _issue_session_tokens,
    promote_enrollment_sessions_after_mfa_setup,
)

logger = logging.getLogger("artha.guard.webauthn")

_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}$"
)


def validate_webauthn_rp_id(raw_rp_id: str) -> str:
    """Validate that WEBAUTHN_RP_ID is a bare domain (no scheme, path, port, or IP)."""
    rp_id = (raw_rp_id or "").strip().lower()
    if not rp_id or "://" in rp_id or "/" in rp_id or ":" in rp_id:
        raise ArthaError(
            code="WEBAUTHN_RP_ID_INVALID",
            message="WebAuthn RP ID must be a valid domain name without scheme, path, or port.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    try:
        ipaddress.ip_address(rp_id)
    except ValueError:
        pass
    else:
        raise ArthaError(
            code="WEBAUTHN_RP_ID_INVALID",
            message="WebAuthn RP ID must be a domain name, not an IP address.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    if rp_id != "localhost" and not _DOMAIN_RE.match(rp_id):
        raise ArthaError(
            code="WEBAUTHN_RP_ID_INVALID",
            message="WebAuthn RP ID must be a valid domain name.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return rp_id


class WebAuthnChallengeStore:
    """Single-use Redis challenge store (fails closed in staging/production)."""

    def __init__(self) -> None:
        self._local: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    def _env_name(self) -> str:
        raw = os.getenv("ARTHA_ENV")
        if raw:
            return raw.lower()
        return get_settings().env.lower()

    def _is_prod_like(self) -> bool:
        return self._env_name() in {"staging", "production"}

    def store(self, challenge_id: str, payload: dict[str, Any], ttl_seconds: int) -> None:
        encoded = json.dumps(payload)
        env = self._env_name()
        redis_url = os.getenv("ARTHA_REDIS_URL", "")

        if not redis_url or env == "test":
            if self._is_prod_like():
                raise ArthaError(
                    code="CHALLENGE_STORE_UNAVAILABLE",
                    message="Distributed challenge store (Redis) is required in staging/production.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            with self._lock:
                self._local[challenge_id] = (encoded, time.monotonic() + ttl_seconds)
            return

        try:
            import redis  # type: ignore[import-untyped]

            client = redis.Redis.from_url(redis_url, socket_timeout=1.0, socket_connect_timeout=1.0)
            client.setex(f"artha:webauthn:challenge:{challenge_id}", ttl_seconds, encoded)
        except (OSError, ImportError, ValueError, RuntimeError) as exc:
            if self._is_prod_like():
                logger.error("Redis WebAuthn challenge store failed (%s).", type(exc).__name__)
                raise ArthaError(
                    code="CHALLENGE_STORE_UNAVAILABLE",
                    message="Passkey challenge service is temporarily unavailable.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                ) from None
            logger.warning("Redis unavailable (%s); using dev challenge store.", type(exc).__name__)
            with self._lock:
                self._local[challenge_id] = (encoded, time.monotonic() + ttl_seconds)

    def consume(self, challenge_id: str) -> dict[str, Any] | None:
        """Atomically fetch and delete a single-use challenge."""
        env = self._env_name()
        redis_url = os.getenv("ARTHA_REDIS_URL", "")

        if not redis_url or env == "test":
            if self._is_prod_like():
                raise ArthaError(
                    code="CHALLENGE_STORE_UNAVAILABLE",
                    message="Distributed challenge store (Redis) is required in staging/production.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            with self._lock:
                entry = self._local.pop(challenge_id, None)
            if entry is None:
                return None
            raw, expires_at = entry
            if time.monotonic() > expires_at:
                return None
            return json.loads(raw)  # type: ignore[no-any-return]

        try:
            import redis  # type: ignore[import-untyped]

            client = redis.Redis.from_url(redis_url, socket_timeout=1.0, socket_connect_timeout=1.0)
            raw_val = client.getdel(f"artha:webauthn:challenge:{challenge_id}")
            if not raw_val:
                return None
            raw_str = raw_val.decode("utf-8") if isinstance(raw_val, bytes) else str(raw_val)
            return json.loads(raw_str)  # type: ignore[no-any-return]
        except (OSError, ImportError, ValueError, RuntimeError) as exc:
            if self._is_prod_like():
                logger.error("Redis WebAuthn challenge consume failed (%s).", type(exc).__name__)
                raise ArthaError(
                    code="CHALLENGE_STORE_UNAVAILABLE",
                    message="Passkey challenge service is temporarily unavailable.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                ) from None
            with self._lock:
                entry = self._local.pop(challenge_id, None)
            if entry is None:
                return None
            raw, expires_at = entry
            return json.loads(raw) if time.monotonic() <= expires_at else None  # type: ignore[no-any-return]

    def reset(self) -> None:
        with self._lock:
            self._local.clear()


challenge_store = WebAuthnChallengeStore()


def _record_security_event(
    db: Session,
    *,
    user_id: uuid.UUID | None,
    event_type: str,
    outcome: str,
    auth_method: str | None = "passkey",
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


def start_passkey_registration(
    db: Session,
    *,
    user: User,
    client_ip: str | None = None,
) -> dict[str, Any]:
    """Generate WebAuthn registration options and store a single-use challenge."""
    settings = get_settings()
    rp_id = validate_webauthn_rp_id(settings.webauthn_rp_id)
    auth_rate_limiter.check(f"passkey_reg_opt:{user.id}")

    existing = list(
        db.scalars(
            select(UserPasskey).where(
                UserPasskey.user_id == user.id, UserPasskey.revoked_at.is_(None)
            )
        )
    )
    exclude_credentials = [
        PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id)) for c in existing
    ]

    user_name = user.email or user.phone or str(user.id)
    display_name = user.display_name or user_name
    options = generate_registration_options(
        rp_id=rp_id,
        rp_name=settings.webauthn_rp_name,
        user_id=user.id.bytes,
        user_name=user_name,
        user_display_name=display_name,
        exclude_credentials=exclude_credentials,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        timeout=settings.webauthn_challenge_ttl_seconds * 1000,
    )

    challenge_id = secrets.token_urlsafe(24)
    challenge_store.store(
        challenge_id,
        {
            "flow": "register",
            "user_id": str(user.id),
            "challenge_b64": bytes_to_base64url(options.challenge),
            "rp_id": settings.webauthn_rp_id,
        },
        ttl_seconds=settings.webauthn_challenge_ttl_seconds,
    )

    return {
        "challenge_id": challenge_id,
        "options": json.loads(options_to_json(options)),
    }


def finish_passkey_registration(
    db: Session,
    *,
    user: User,
    challenge_id: str,
    credential: dict[str, Any],
    device_name: str | None = None,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> UserPasskey:
    """Verify WebAuthn registration response and persist the passkey credential."""
    settings = get_settings()
    auth_rate_limiter.check(f"passkey_reg_verify:{user.id}")

    stored = challenge_store.consume(challenge_id)
    if (
        stored is None
        or stored.get("flow") != "register"
        or stored.get("user_id") != str(user.id)
        or stored.get("rp_id") != settings.webauthn_rp_id
    ):
        _record_security_event(
            db,
            user_id=user.id,
            event_type="passkey_registration_failed",
            outcome="failure",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"reason": "invalid_or_expired_challenge"},
        )
        db.commit()
        raise ArthaError(
            code="WEBAUTHN_CHALLENGE_INVALID",
            message="Passkey registration challenge is invalid or expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        verification = verify_registration_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(str(stored["challenge_b64"])),
            expected_origin=settings.webauthn_origin_list,
            expected_rp_id=settings.webauthn_rp_id,
            require_user_verification=True,
        )
    except WebAuthnException as exc:
        _record_security_event(
            db,
            user_id=user.id,
            event_type="passkey_registration_failed",
            outcome="failure",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"reason": type(exc).__name__},
        )
        db.commit()
        raise ArthaError(
            code="WEBAUTHN_VERIFICATION_FAILED",
            message="Passkey registration verification failed.",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from None

    cred_id_b64 = bytes_to_base64url(verification.credential_id)
    existing_cred = db.scalar(select(UserPasskey).where(UserPasskey.credential_id == cred_id_b64))
    if existing_cred is not None:
        raise ArthaError(
            code="PASSKEY_ALREADY_REGISTERED",
            message="This passkey credential is already registered.",
            status_code=status.HTTP_409_CONFLICT,
        )

    transports_raw = credential.get("response", {}).get("transports")
    transports = (
        [str(t) for t in transports_raw if isinstance(t, str)]
        if isinstance(transports_raw, list)
        else []
    )

    passkey = UserPasskey(
        user_id=user.id,
        credential_id=cred_id_b64,
        public_key_b64=bytes_to_base64url(verification.credential_public_key),
        sign_count=verification.sign_count,
        transports=transports,
        aaguid=str(verification.aaguid) if verification.aaguid else None,
        device_name=(device_name or "Passkey").strip()[:120] or "Passkey",
        backup_eligible=bool(verification.credential_backed_up),
        backup_state=bool(verification.credential_backed_up),
    )
    db.add(passkey)
    db.flush()

    _record_security_event(
        db,
        user_id=user.id,
        event_type="passkey_registered",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
        details={"passkey_id": str(passkey.id)},
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.passkey_registered",
        resource_type="user_passkey",
        resource_id=str(passkey.id),
    )
    promote_enrollment_sessions_after_mfa_setup(db, user_id=user.id, factor_amr="passkey")
    db.commit()
    db.refresh(passkey)
    return passkey


def start_passkey_authentication(
    db: Session,
    *,
    identifier: str | None = None,
    client_ip: str = "unknown",
) -> dict[str, Any]:
    """Generate WebAuthn authentication options for discoverable or account-scoped login."""
    settings = get_settings()
    validate_webauthn_rp_id(settings.webauthn_rp_id)
    auth_rate_limiter.check(f"passkey_auth_opt:{client_ip}")

    allow_credentials: list[PublicKeyCredentialDescriptor] | None = None
    expected_user_id: str | None = None

    if identifier and identifier.strip():
        cleaned = identifier.strip()
        user = db.scalar(
            select(User).where(or_(User.email == cleaned.lower(), User.phone == cleaned))
        )
        if user is not None and user.status == "active":
            expected_user_id = str(user.id)
            creds = list(
                db.scalars(
                    select(UserPasskey).where(
                        UserPasskey.user_id == user.id, UserPasskey.revoked_at.is_(None)
                    )
                )
            )
            if creds:
                allow_credentials = [
                    PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id))
                    for c in creds
                ]
        # Anti-enumeration: always return a synthetic credential descriptor when an identifier
        # was supplied but has no active passkeys, so response shape never leaks account existence.
        if allow_credentials is None:
            secret = settings.otp_hmac_secret.get_secret_value().encode("utf-8")
            dummy_id = hmac.new(secret, cleaned.lower().encode("utf-8"), hashlib.sha256).digest()
            allow_credentials = [PublicKeyCredentialDescriptor(id=dummy_id)]

    options = generate_authentication_options(
        rp_id=settings.webauthn_rp_id,
        allow_credentials=allow_credentials,
        user_verification=UserVerificationRequirement.REQUIRED,
        timeout=settings.webauthn_challenge_ttl_seconds * 1000,
    )

    challenge_id = secrets.token_urlsafe(24)
    challenge_store.store(
        challenge_id,
        {
            "flow": "authenticate",
            "expected_user_id": expected_user_id,
            "challenge_b64": bytes_to_base64url(options.challenge),
            "rp_id": settings.webauthn_rp_id,
        },
        ttl_seconds=settings.webauthn_challenge_ttl_seconds,
    )

    return {
        "challenge_id": challenge_id,
        "options": json.loads(options_to_json(options)),
    }


def finish_passkey_authentication(
    db: Session,
    *,
    challenge_id: str,
    credential: dict[str, Any],
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> TokenResponse:
    """Verify WebAuthn assertion, enforce counter & UV semantics, and issue ARTHA session."""
    settings = get_settings()
    auth_rate_limiter.check(f"passkey_auth_verify:{client_ip}")

    stored = challenge_store.consume(challenge_id)
    if (
        stored is None
        or stored.get("flow") != "authenticate"
        or stored.get("rp_id") != settings.webauthn_rp_id
    ):
        _record_security_event(
            db,
            user_id=None,
            event_type="passkey_login_failed",
            outcome="failure",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"reason": "invalid_or_expired_challenge"},
        )
        db.commit()
        raise ArthaError(
            code="WEBAUTHN_CHALLENGE_INVALID",
            message="Passkey authentication challenge is invalid or expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    raw_cred_id = str(credential.get("id") or credential.get("rawId") or "")
    passkey = db.scalar(
        select(UserPasskey).where(
            UserPasskey.credential_id == raw_cred_id, UserPasskey.revoked_at.is_(None)
        )
    )
    if passkey is None:
        _record_security_event(
            db,
            user_id=None,
            event_type="passkey_login_failed",
            outcome="failure",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"reason": "unknown_or_revoked_credential"},
        )
        db.commit()
        raise ArthaError(
            code="WEBAUTHN_CREDENTIAL_INVALID",
            message="Passkey credential is unknown or revoked.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    expected_user_id = stored.get("expected_user_id")
    if expected_user_id is not None and str(passkey.user_id) != str(expected_user_id):
        _record_security_event(
            db,
            user_id=passkey.user_id,
            event_type="passkey_login_failed",
            outcome="blocked",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"reason": "credential_ownership_mismatch"},
        )
        db.commit()
        raise ArthaError(
            code="WEBAUTHN_CREDENTIAL_INVALID",
            message="Passkey credential does not match the requested account.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = db.get(User, passkey.user_id)
    if user is None or user.status != "active":
        raise ArthaError(
            code="ACCOUNT_DISABLED",
            message="This account is currently disabled.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    try:
        verification = verify_authentication_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(str(stored["challenge_b64"])),
            expected_rp_id=settings.webauthn_rp_id,
            expected_origin=settings.webauthn_origin_list,
            credential_public_key=base64url_to_bytes(passkey.public_key_b64),
            credential_current_sign_count=passkey.sign_count,
            require_user_verification=True,
        )
    except WebAuthnException as exc:
        msg_lower = str(exc).lower()
        is_clone = "sign count" in msg_lower or "sign_count" in msg_lower
        _record_security_event(
            db,
            user_id=user.id,
            event_type="passkey_clone_suspected" if is_clone else "passkey_login_failed",
            outcome="blocked" if is_clone else "failure",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"reason": type(exc).__name__},
        )
        db.commit()
        if is_clone:
            raise ArthaError(
                code="WEBAUTHN_CLONED_CREDENTIAL",
                message="Passkey signature counter regression detected.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            ) from None
        raise ArthaError(
            code="WEBAUTHN_VERIFICATION_FAILED",
            message="Passkey signature verification failed.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from None

    # Signature counter semantics:
    # - Both 0 -> valid (many platform passkeys do not increment counters)
    # - Either > 0 and new <= old -> potential cloned authenticator
    old_count = int(passkey.sign_count)
    new_count = int(verification.new_sign_count)
    if (old_count > 0 or new_count > 0) and new_count <= old_count:
        _record_security_event(
            db,
            user_id=user.id,
            event_type="passkey_clone_suspected",
            outcome="blocked",
            ip_address=client_ip,
            user_agent=user_agent,
            details={"old_count": old_count, "new_count": new_count},
        )
        db.commit()
        raise ArthaError(
            code="WEBAUTHN_CLONED_CREDENTIAL",
            message="Passkey signature counter regression detected.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    now = datetime.now(UTC)
    passkey.sign_count = new_count
    passkey.last_used_at = now

    # Passkey with User Verification satisfies MFA without redundant TOTP prompt
    tokens, _ = _issue_session_tokens(
        db,
        user=user,
        amr=["passkey", "uv"],
        mfa_verified=True,
        mfa_enrollment_required=False,
    )
    _record_security_event(
        db,
        user_id=user.id,
        event_type="passkey_login",
        outcome="success",
        ip_address=client_ip,
        user_agent=user_agent,
        details={"passkey_id": str(passkey.id), "uv": True},
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.passkey_login",
        resource_type="user_passkey",
        resource_id=str(passkey.id),
    )
    db.commit()
    return tokens


def list_user_passkeys(db: Session, *, user: User) -> list[UserPasskey]:
    return list(
        db.scalars(
            select(UserPasskey)
            .where(UserPasskey.user_id == user.id, UserPasskey.revoked_at.is_(None))
            .order_by(UserPasskey.created_at.desc())
        )
    )


def rename_user_passkey(
    db: Session, *, user: User, passkey_id: uuid.UUID, device_name: str
) -> UserPasskey:
    passkey = db.get(UserPasskey, passkey_id)
    if passkey is None or passkey.user_id != user.id or passkey.revoked_at is not None:
        raise ArthaError(
            code="PASSKEY_NOT_FOUND",
            message="Passkey not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    passkey.device_name = device_name.strip()[:120] or "Passkey"
    _record_security_event(
        db,
        user_id=user.id,
        event_type="passkey_renamed",
        outcome="success",
        details={"passkey_id": str(passkey.id)},
    )
    db.commit()
    db.refresh(passkey)
    return passkey


def revoke_user_passkey(db: Session, *, user: User, passkey_id: uuid.UUID) -> None:
    passkey = db.get(UserPasskey, passkey_id)
    if passkey is None or passkey.user_id != user.id or passkey.revoked_at is not None:
        raise ArthaError(
            code="PASSKEY_NOT_FOUND",
            message="Passkey not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    passkey.revoked_at = datetime.now(UTC)
    _record_security_event(
        db,
        user_id=user.id,
        event_type="passkey_revoked",
        outcome="success",
        details={"passkey_id": str(passkey.id)},
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.passkey_revoked",
        resource_type="user_passkey",
        resource_id=str(passkey.id),
    )
    db.commit()
