"""FastAPI router for ARTHA GUARD authentication and user profile endpoints."""

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import auth_rate_limiter
from app.models import User
from app.modules.artha_guard.dependencies import get_current_user
from app.modules.artha_guard.google_oidc import complete_google_oidc, start_google_oidc
from app.modules.artha_guard.otp_service import request_otp, verify_otp
from app.modules.artha_guard.schemas import (
    AccountSetupRequest,
    DeletionRequestResponse,
    EmailOtpRequest,
    EmailOtpVerifyRequest,
    GoogleCallbackRequest,
    GoogleStartResponse,
    LoginRequest,
    LogoutRequest,
    OtpRequestResponse,
    PhoneOtpRequest,
    PhoneOtpVerifyRequest,
    RefreshRequest,
    RegisterRequest,
    SessionRevokeRequest,
    SessionSummaryResponse,
    TokenResponse,
    UpdateProfileRequest,
    UserProfileResponse,
)
from app.modules.artha_guard.service import (
    authenticate_user,
    complete_account_setup,
    complete_onboarding,
    list_user_sessions,
    logout_session,
    register_user,
    request_account_deletion,
    revoke_user_sessions,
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


@auth_router.post("/otp/email/request", response_model=OtpRequestResponse)
def request_email_otp(
    payload: EmailOtpRequest, request: Request, db: Session = Depends(get_db)
) -> OtpRequestResponse:
    client_ip = request.client.host if request.client else "unknown"
    res = request_otp(
        db, channel="email", raw_identifier=payload.email, client_ip=client_ip
    )
    return OtpRequestResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/otp/email/verify", response_model=TokenResponse)
def verify_email_otp(
    payload: EmailOtpVerifyRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    return verify_otp(
        db,
        channel="email",
        raw_identifier=payload.email,
        otp_code=payload.code,
        client_ip=client_ip,
    )


@auth_router.post("/otp/phone/request", response_model=OtpRequestResponse)
def request_phone_otp(
    payload: PhoneOtpRequest, request: Request, db: Session = Depends(get_db)
) -> OtpRequestResponse:
    client_ip = request.client.host if request.client else "unknown"
    res = request_otp(
        db,
        channel="phone",
        raw_identifier=payload.phone,
        client_ip=client_ip,
        default_country_code=payload.country_code,
    )
    return OtpRequestResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/otp/phone/verify", response_model=TokenResponse)
def verify_phone_otp(
    payload: PhoneOtpVerifyRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    return verify_otp(
        db,
        channel="phone",
        raw_identifier=payload.phone,
        otp_code=payload.code,
        client_ip=client_ip,
        default_country_code=payload.country_code,
    )


@auth_router.get("/google/start", response_model=GoogleStartResponse)
def google_oidc_start(
    redirect_uri: str = Query(min_length=8, max_length=512),
    db: Session = Depends(get_db),
) -> GoogleStartResponse:
    res = start_google_oidc(db, redirect_uri=redirect_uri)
    return GoogleStartResponse(**res)


@auth_router.post("/google/callback", response_model=TokenResponse)
def google_oidc_callback(
    payload: GoogleCallbackRequest, db: Session = Depends(get_db)
) -> TokenResponse:
    return complete_google_oidc(
        db,
        code=payload.code,
        state=payload.state,
        redirect_uri=payload.redirect_uri,
    )


@auth_router.post("/onboarding/complete", response_model=UserProfileResponse)
def onboarding_complete(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    return UserProfileResponse.model_validate(complete_onboarding(db, current_user))


@auth_router.post("/setup", response_model=UserProfileResponse)
def account_setup(
    payload: AccountSetupRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    client_ip = request.client.host if request.client else None
    updated = complete_account_setup(db, user=current_user, payload=payload, client_ip=client_ip)
    return UserProfileResponse.model_validate(updated)


@auth_router.get("/sessions", response_model=list[SessionSummaryResponse])
def get_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SessionSummaryResponse]:
    return [SessionSummaryResponse.model_validate(s) for s in list_user_sessions(db, current_user)]


@auth_router.post("/sessions/revoke")
def revoke_sessions(
    payload: SessionRevokeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    count = revoke_user_sessions(
        db,
        user=current_user,
        token_family_id=payload.token_family_id,
        revoke_all=payload.revoke_all,
    )
    return {"revoked_count": count}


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
