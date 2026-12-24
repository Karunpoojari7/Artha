"""FastAPI router for ARTHA GUARD authentication and user profile endpoints."""

import hashlib
import hmac
import secrets

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import User
from app.modules.artha_guard.dependencies import get_current_user
from app.modules.artha_guard.google_oidc import complete_google_oidc, start_google_oidc
from app.modules.artha_guard.otp_service import (
    confirm_password_reset,
    request_otp,
    request_password_reset,
    resend_phone_otp,
    verify_otp,
)
from app.modules.artha_guard.schemas import (
    AccountSetupRequest,
    BrowserTokenResponse,
    DeletionRequestResponse,
    EmailOtpRequest,
    EmailOtpVerifyRequest,
    GoogleCallbackRequest,
    GoogleStartResponse,
    LoginRequest,
    LogoutRequest,
    OtpRequestResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetResponse,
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

_REFRESH_COOKIE_NAME = "artha_refresh_token"
_CSRF_COOKIE_NAME = "artha_csrf_token"
_OIDC_BIND_COOKIE_NAME = "artha_oidc_bind"


def _finalize_browser_token_response(
    response: Response, tokens: TokenResponse
) -> BrowserTokenResponse:
    _set_session_cookies(response, tokens.refresh_token)
    return BrowserTokenResponse(
        access_token=tokens.access_token,
        token_type=tokens.token_type,
        expires_in=tokens.expires_in,
    )


def _require_cookie_refresh_and_csrf(request: Request) -> str:
    cookie_token = request.cookies.get(_REFRESH_COOKIE_NAME)
    if not cookie_token:
        raise ArthaError(
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token cookie is required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    csrf_cookie = request.cookies.get(_CSRF_COOKIE_NAME, "")
    csrf_header = request.headers.get("X-CSRF-Token", "")
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise ArthaError(
            code="CSRF_VALIDATION_FAILED",
            message="CSRF token validation failed.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return cookie_token


def _set_session_cookies(response: Response, refresh_token: str) -> None:
    settings = get_settings()
    secure_cookie = settings.env in {"staging", "production"}
    max_age = settings.refresh_token_expire_days * 86400
    response.set_cookie(
        key=_REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        path="/v1/auth",
        max_age=max_age,
    )
    response.set_cookie(
        key=_CSRF_COOKIE_NAME,
        value=secrets.token_urlsafe(24),
        httponly=False,
        secure=secure_cookie,
        samesite="lax",
        path="/",
        max_age=max_age,
    )


def _clear_session_cookies(response: Response) -> None:
    response.delete_cookie(key=_REFRESH_COOKIE_NAME, path="/v1/auth")
    response.delete_cookie(key=_CSRF_COOKIE_NAME, path="/")


def _hash_oidc_bind(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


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


@auth_router.post("/login", response_model=BrowserTokenResponse)
def login(
    payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> BrowserTokenResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"login:{client_host}:{payload.identifier.lower()}")
    tokens = authenticate_user(db, payload)
    return _finalize_browser_token_response(response, tokens)


@auth_router.post("/refresh", response_model=BrowserTokenResponse)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> BrowserTokenResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"refresh:{client_host}")
    raw_refresh = _require_cookie_refresh_and_csrf(request)
    tokens = rotate_refresh_token(db, raw_refresh)
    return _finalize_browser_token_response(response, tokens)


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    raw_refresh = request.cookies.get(_REFRESH_COOKIE_NAME)
    if raw_refresh:
        csrf_cookie = request.cookies.get(_CSRF_COOKIE_NAME, "")
        csrf_header = request.headers.get("X-CSRF-Token", "")
        if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
            raise ArthaError(
                code="CSRF_VALIDATION_FAILED",
                message="CSRF token validation failed.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        logout_session(db, raw_refresh)
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_session_cookies(resp)
    return resp


@auth_router.post("/otp/email/request", response_model=OtpRequestResponse)
def request_email_otp(
    payload: EmailOtpRequest, request: Request, db: Session = Depends(get_db)
) -> OtpRequestResponse:
    client_ip = request.client.host if request.client else "unknown"
    res = request_otp(
        db,
        channel="email",
        raw_identifier=payload.email,
        client_ip=client_ip,
        purpose=payload.purpose,
    )
    return OtpRequestResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/otp/email/verify", response_model=BrowserTokenResponse)
def verify_email_otp(
    payload: EmailOtpVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> BrowserTokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    tokens = verify_otp(
        db,
        channel="email",
        raw_identifier=payload.email,
        otp_code=payload.code,
        client_ip=client_ip,
        purpose=payload.purpose,
    )
    return _finalize_browser_token_response(response, tokens)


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
        purpose=payload.purpose,
        default_country_code=payload.country_code,
    )
    return OtpRequestResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/otp/phone/verify", response_model=BrowserTokenResponse)
def verify_phone_otp(
    payload: PhoneOtpVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> BrowserTokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    tokens = verify_otp(
        db,
        channel="phone",
        raw_identifier=payload.phone,
        otp_code=payload.code,
        client_ip=client_ip,
        purpose=payload.purpose,
        default_country_code=payload.country_code,
    )
    return _finalize_browser_token_response(response, tokens)


@auth_router.get("/google/start", response_model=GoogleStartResponse)
def google_oidc_start(
    request: Request,
    response: Response,
    redirect_uri: str = Query(min_length=8, max_length=512),
    db: Session = Depends(get_db),
) -> GoogleStartResponse:
    client_ip = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"google_start:{client_ip}")
    bind_secret = secrets.token_urlsafe(32)
    res = start_google_oidc(
        db, redirect_uri=redirect_uri, browser_binding_hash=_hash_oidc_bind(bind_secret)
    )
    settings = get_settings()
    response.set_cookie(
        key=_OIDC_BIND_COOKIE_NAME,
        value=bind_secret,
        httponly=True,
        secure=settings.env in {"staging", "production"},
        samesite="lax",
        path="/v1/auth/google",
        max_age=600,
    )
    return GoogleStartResponse(**res)


@auth_router.post("/google/callback", response_model=BrowserTokenResponse)
def google_oidc_callback(
    payload: GoogleCallbackRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> BrowserTokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"google_callback:{client_ip}")
    bind_secret = request.cookies.get(_OIDC_BIND_COOKIE_NAME)
    if not bind_secret:
        raise ArthaError(
            code="OIDC_BROWSER_BINDING_MISSING",
            message="Missing Google sign-in browser binding cookie.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    tokens = complete_google_oidc(
        db,
        code=payload.code,
        state=payload.state,
        redirect_uri=payload.redirect_uri,
        browser_binding_hash=_hash_oidc_bind(bind_secret),
    )
    response.delete_cookie(key=_OIDC_BIND_COOKIE_NAME, path="/v1/auth/google")
    return _finalize_browser_token_response(response, tokens)


# Separate Native Mobile / Non-Browser Authentication Contract (never used by browser UI)
@auth_router.post("/mobile/login", response_model=TokenResponse)
def mobile_login(
    payload: LoginRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"login:{client_host}:{payload.identifier.lower()}")
    return authenticate_user(db, payload)


@auth_router.post("/mobile/refresh", response_model=TokenResponse)
def mobile_refresh(
    payload: RefreshRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"refresh:{client_host}")
    if not payload.refresh_token:
        raise ArthaError(
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token is required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return rotate_refresh_token(db, payload.refresh_token)


@auth_router.post("/mobile/logout", status_code=status.HTTP_204_NO_CONTENT)
def mobile_logout(payload: LogoutRequest, db: Session = Depends(get_db)) -> Response:
    if payload.refresh_token:
        logout_session(db, payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@auth_router.post("/mobile/otp/email/verify", response_model=TokenResponse)
def mobile_verify_email_otp(
    payload: EmailOtpVerifyRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    return verify_otp(
        db,
        channel="email",
        raw_identifier=payload.email,
        otp_code=payload.code,
        client_ip=client_ip,
        purpose=payload.purpose,
    )


@auth_router.post("/mobile/otp/phone/verify", response_model=TokenResponse)
def mobile_verify_phone_otp(
    payload: PhoneOtpVerifyRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    return verify_otp(
        db,
        channel="phone",
        raw_identifier=payload.phone,
        otp_code=payload.code,
        client_ip=client_ip,
        purpose=payload.purpose,
        default_country_code=payload.country_code,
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


@auth_router.post("/otp/phone/resend", response_model=OtpRequestResponse)
def resend_phone_otp_endpoint(
    payload: PhoneOtpRequest, request: Request, db: Session = Depends(get_db)
) -> OtpRequestResponse:
    client_ip = request.client.host if request.client else "unknown"
    res = resend_phone_otp(
        db,
        raw_identifier=payload.phone,
        client_ip=client_ip,
        purpose=payload.purpose,
        default_country_code=payload.country_code,
    )
    return OtpRequestResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/password-reset/request", response_model=OtpRequestResponse)
def password_reset_request_endpoint(
    payload: PasswordResetRequest, request: Request, db: Session = Depends(get_db)
) -> OtpRequestResponse:
    client_ip = request.client.host if request.client else "unknown"
    res = request_password_reset(db, raw_email=payload.email, client_ip=client_ip)
    return OtpRequestResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/password-reset/confirm", response_model=PasswordResetResponse)
def password_reset_confirm_endpoint(
    payload: PasswordResetConfirmRequest, request: Request, db: Session = Depends(get_db)
) -> PasswordResetResponse:
    client_ip = request.client.host if request.client else "unknown"
    res = confirm_password_reset(
        db,
        raw_email=payload.email,
        otp_code=payload.code,
        new_password=payload.new_password,
        client_ip=client_ip,
    )
    return PasswordResetResponse(**res)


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
