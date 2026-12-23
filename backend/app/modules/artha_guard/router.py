"""FastAPI router for ARTHA GUARD authentication and user profile endpoints."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import auth_rate_limiter
from app.models import User
from app.modules.artha_guard.dependencies import get_current_user
from app.modules.artha_guard.schemas import (
    DeletionRequestResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserProfileResponse,
)
from app.modules.artha_guard.service import (
    authenticate_user,
    logout_session,
    register_user,
    request_account_deletion,
    rotate_refresh_token,
    update_user_profile,
)

auth_router = APIRouter(prefix="/auth", tags=["ARTHA GUARD - Authentication"])
users_router = APIRouter(prefix="/users", tags=["ARTHA GUARD - Users"])


@auth_router.post(
    "/register",
    response_model=UserProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest, request: Request, db: Session = Depends(get_db)
) -> UserProfileResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"register:{client_host}:{payload.email.lower()}")
    user = register_user(db, payload)
    return UserProfileResponse.model_validate(user)


@auth_router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"login:{client_host}:{payload.identifier.lower()}")
    return authenticate_user(db, payload)


@auth_router.post("/refresh", response_model=TokenResponse)
def refresh(
    payload: RefreshRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"refresh:{client_host}")
    return rotate_refresh_token(db, payload.refresh_token)


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: LogoutRequest, db: Session = Depends(get_db)) -> Response:
    logout_session(db, payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@users_router.get("/me", response_model=UserProfileResponse)
def read_me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    return UserProfileResponse.model_validate(current_user)


@users_router.patch("/me", response_model=UserProfileResponse)
def update_me(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    updated = update_user_profile(db, current_user, payload)
    return UserProfileResponse.model_validate(updated)


@users_router.delete("/me", response_model=DeletionRequestResponse)
def delete_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeletionRequestResponse:
    request_account_deletion(db, current_user)
    return DeletionRequestResponse(
        status="deletion_requested",
        message=(
            "Account deletion request recorded. Active sessions have been revoked; "
            "records subject to lawful retention obligations will be handled per policy."
        ),
    )
