"""FastAPI authentication, RBAC, and object-ownership dependencies."""

import time
import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import ArthaError
from app.models import User
from app.modules.artha_guard.security import decode_access_token

_bearer_scheme = HTTPBearer(auto_error=False)
_PRIVILEGED_ROLES = frozenset({"analyst", "admin"})


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate Bearer JWT and return the active User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise ArthaError(
            code="AUTHENTICATION_REQUIRED",
            message="Valid authentication credentials are required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, ValueError):
        raise ArthaError(
            code="INVALID_TOKEN",
            message="The access token is invalid or expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from None

    user = db.get(User, user_id)
    if user is None or user.status != "active":
        raise ArthaError(
            code="AUTHENTICATION_REQUIRED",
            message="Account is inactive or unavailable.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    request.state.auth_claims = payload
    return user


def require_roles(*allowed_roles: str) -> Callable[[Request, User], User]:
    """Enforce RBAC and mandatory privileged-role MFA on an endpoint."""

    def _checker(request: Request, current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise ArthaError(
                code="FORBIDDEN",
                message="You do not have permission to perform this action.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        settings = get_settings()
        if settings.enforce_privileged_mfa and current_user.role in _PRIVILEGED_ROLES:
            claims = getattr(request.state, "auth_claims", {}) or {}
            if claims.get("mfa_enrollment_required"):
                raise ArthaError(
                    code="MFA_ENROLLMENT_REQUIRED",
                    message="Privileged accounts must enroll a Passkey or TOTP authenticator first.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            if claims.get("mfa_verified") is not True:
                raise ArthaError(
                    code="MFA_VERIFICATION_REQUIRED",
                    message="Multi-factor authentication is required for this role.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
        return current_user

    return _checker


def require_fresh_auth(max_age_seconds: int | None = None) -> Callable[[Request, User], User]:
    """Require recent authentication (step-up) for sensitive administrative/security actions."""

    def _checker(request: Request, current_user: User = Depends(get_current_user)) -> User:
        settings = get_settings()
        claims = getattr(request.state, "auth_claims", {}) or {}
        if (
            settings.enforce_privileged_mfa
            and current_user.role in _PRIVILEGED_ROLES
            and claims.get("mfa_verified") is not True
        ):
            raise ArthaError(
                code="MFA_VERIFICATION_REQUIRED",
                message="Multi-factor authentication is required for sensitive operations.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        limit = max_age_seconds if max_age_seconds is not None else settings.step_up_max_age_seconds
        auth_time = claims.get("auth_time")
        if not isinstance(auth_time, int) or (int(time.time()) - auth_time) > limit:
            raise ArthaError(
                code="FRESH_AUTH_REQUIRED",
                message="Recent reauthentication is required for this sensitive operation.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return current_user

    return _checker


def enforce_ownership(
    owner_id: uuid.UUID,
    current_user: User,
    *,
    allow_roles: tuple[str, ...] = (),
) -> None:
    """Enforce server-side object ownership to prevent BOLA/IDOR."""
    if owner_id != current_user.id and current_user.role not in allow_roles:
        raise ArthaError(
            code="FORBIDDEN",
            message="You do not have access to this resource.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
