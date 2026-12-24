"""Cryptographic helpers for Argon2id password hashing and JWT/refresh/MFA tokens."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings

_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def generate_refresh_token() -> str:
    """Generate a high-entropy opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest so raw refresh tokens are never stored in the database."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    amr: list[str] | None = None,
    mfa_verified: bool = False,
    mfa_level: str | None = None,
    mfa_enrollment_required: bool = False,
    auth_time: int | None = None,
) -> tuple[str, int]:
    """Create a short-lived signed JWT access token with authentication-method claims."""
    settings = get_settings()
    now = datetime.now(UTC)
    now_ts = int(now.timestamp())
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + expires_delta
    resolved_amr = amr if amr is not None else ["pwd"]
    if mfa_level is not None:
        resolved_level = mfa_level
    elif mfa_verified:
        resolved_level = "recovery" if "recovery_code" in resolved_amr else "strong"
    else:
        resolved_level = "none"
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "amr": resolved_amr,
        "mfa_verified": bool(mfa_verified),
        "mfa_level": resolved_level,
        "mfa_enrollment_required": bool(mfa_enrollment_required),
        "auth_time": int(auth_time if auth_time is not None else now_ts),
        "jti": uuid.uuid4().hex,
        "iat": now_ts,
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict[str, object]:
    """Validate and decode a JWT access token."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "role", "type", "exp", "iat"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


def create_mfa_challenge_token(
    *,
    user_id: uuid.UUID,
    role: str,
    amr: list[str],
    ttl_seconds: int = 300,
) -> tuple[str, str, int]:
    """Create a short-lived, single-use MFA challenge token (never usable as access token)."""
    settings = get_settings()
    now = datetime.now(UTC)
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "mfa_challenge",
        "amr": amr,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    token = jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return token, jti, ttl_seconds


def decode_mfa_challenge_token(token: str) -> dict[str, object]:
    """Validate and decode a short-lived MFA challenge token."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "role", "type", "jti", "exp", "iat"]},
    )
    if payload.get("type") != "mfa_challenge":
        raise jwt.InvalidTokenError("Invalid MFA challenge token type")
    return payload
