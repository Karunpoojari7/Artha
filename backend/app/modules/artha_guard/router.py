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

_REFRESH_COOKIE_NAME = "artha_refresh_token"
_CSRF_COOKIE_NAME = "artha_csrf_token"
_OIDC_BIND_COOKIE_NAME = "artha_oidc_bind"


def _is_browser_client(request: Request) -> bool:
    return request.headers.get("X-ARTHA-Client", "").lower() == "browser"


def _finalize_token_response(
    request: Request, response: Response, tokens: TokenResponse
) -> TokenResponse:
    assert tokens.refresh_token is not None
    _set_session_cookies(response, tokens.refresh_token)
    if _is_browser_client(request):
        return TokenResponse(
            access_token=tokens.access_token,
            refresh_token=None,
            token_type=tokens.token_type,
            expires_in=tokens.expires_in,
        )
    return tokens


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


def _resolve_refresh_and_check_csrf(request: Request, body_token: str | None) -> str:
    if body_token:
        return body_token
    cookie_token = request.cookies.get(_REFRESH_COOKIE_NAME)
    if not cookie_token:
        raise ArthaError(
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token is required.",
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


@auth_router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> TokenResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"login:{client_host}:{payload.identifier.lower()}")
    tokens = authenticate_user(db, payload)
    return _finalize_token_response(request, response, tokens)


@auth_router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = None,
    db: Session = Depends(get_db),
) -> TokenResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"refresh:{client_host}")
    raw_refresh = _resolve_refresh_and_check_csrf(
        request, payload.refresh_token if payload else None
    )
    tokens = rotate_refresh_token(db, raw_refresh)
    return _finalize_token_response(request, response, tokens)


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    payload: LogoutRequest | None = None,
    db: Session = Depends(get_db),
) -> Response:
    raw_refresh = (payload.refresh_token if payload else None) or request.cookies.get(
        _REFRESH_COOKIE_NAME
    )
    if raw_refresh:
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


@auth_router.post("/otp/email/verify", response_model=TokenResponse)
def verify_email_otp(
    payload: EmailOtpVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    tokens = verify_otp(
        db,
        channel="email",
        raw_identifier=payload.email,
        otp_code=payload.code,
        client_ip=client_ip,
        purpose=payload.purpose,
    )
    return _finalize_token_response(request, response, tokens)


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


@auth_router.post("/otp/phone/verify", response_model=TokenResponse)
def verify_phone_otp(
    payload: PhoneOtpVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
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
    return _finalize_token_response(request, response, tokens)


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


@auth_router.post("/google/callback", response_model=TokenResponse)
def google_oidc_callback(
    payload: GoogleCallbackRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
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
    return _finalize_token_response(request, response, tokens)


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
