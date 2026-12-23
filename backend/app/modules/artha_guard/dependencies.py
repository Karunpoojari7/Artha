"""FastAPI authentication, RBAC, and object-ownership dependencies."""

import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ArthaError
from app.models import User
from app.modules.artha_guard.security import decode_access_token

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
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
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """Enforce role-based access control (RBAC) on an endpoint."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise ArthaError(
                code="FORBIDDEN",
                message="You do not have permission to perform this action.",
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
