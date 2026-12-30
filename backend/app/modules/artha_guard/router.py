"""FastAPI router for ARTHA GUARD authentication and user profile endpoints."""

import hashlib
import hmac
import secrets
import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import User
from app.modules.artha_guard.dependencies import (
    get_current_user,
    require_fresh_auth,
    require_roles,
)
from app.modules.artha_guard.google_oidc import (
    complete_google_oidc_user,
    start_google_oidc,
)
from app.modules.artha_guard.mfa_service import (
    MfaChallengeResult,
    complete_mfa_challenge,
    evaluate_login_mfa,
)
from app.modules.artha_guard.otp_service import (
    confirm_password_reset,
    request_otp,
    request_password_reset,
    resend_phone_otp,
    verify_otp,
)
from app.modules.artha_guard.recovery_service import (
    admin_reset_user_mfa,
    generate_recovery_codes,
    get_recovery_codes_status,
    recover_account_with_code,
)
from app.modules.artha_guard.schemas import (
    AccountSetupRequest,
    AdminMfaResetRequest,
    AdminMfaResetResponse,
    BrowserTokenResponse,
    DeletionRequestResponse,
    EmailOtpRequest,
    EmailOtpVerifyRequest,
    GoogleCallbackRequest,
    GoogleStartResponse,
    LoginRequest,
    LogoutRequest,
    MfaChallengeResponse,
    MfaVerifyRequest,
    MobileGoogleCallbackRequest,
    MobileGoogleStartResponse,
    OtpRequestResponse,
    PasskeyAuthOptionsRequest,
    PasskeyAuthVerifyRequest,
    PasskeyChallengeResponse,
    PasskeyRegisterVerifyRequest,
    PasskeyRenameRequest,
    PasskeySummaryResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetResponse,
    PhoneOtpRequest,
    PhoneOtpVerifyRequest,
    RecoveryAccountVerifyRequest,
    RecoveryCodesGeneratedResponse,
    RecoveryCodesStatusResponse,
    RefreshRequest,
    RegisterRequest,
    SessionRevokeRequest,
    SessionSummaryResponse,
    TokenResponse,
    TotpCodeRequest,
    TotpEnrollStartResponse,
    TotpReauthRequest,
    TotpStatusResponse,
    TotpVerifyResponse,
    UpdateProfileRequest,
    UserProfileResponse,
)
from app.modules.artha_guard.service import (
    complete_account_setup,
    complete_onboarding,
    list_user_sessions,
    logout_session,
    register_user,
    request_account_deletion,
    revoke_session_by_id,
    revoke_user_sessions,
    rotate_refresh_token,
    update_user_profile,
    verify_password_credentials,
)
from app.modules.artha_guard.totp_service import (
    confirm_totp_enrollment,
    disable_totp_factor,
    get_totp_status,
    reset_totp_factor,
    start_totp_enrollment,
    verify_totp_for_user,
)
from app.modules.artha_guard.webauthn_service import (
    finish_passkey_authentication,
    finish_passkey_registration,
    list_user_passkeys,
    rename_user_passkey,
    revoke_user_passkey,
    start_passkey_authentication,
    start_passkey_registration,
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


@auth_router.post("/login", response_model=BrowserTokenResponse | MfaChallengeResponse)
def login(
    payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> BrowserTokenResponse | MfaChallengeResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"login:{client_host}:{payload.identifier.lower()}")
    user = verify_password_credentials(db, payload)
    outcome = evaluate_login_mfa(
        db,
        user=user,
        auth_method="pwd",
        mfa_satisfied=False,
        client_ip=client_host,
        user_agent=request.headers.get("User-Agent"),
    )
    if isinstance(outcome, MfaChallengeResult):
        return MfaChallengeResponse(
            mfa_required=True,
            mfa_challenge_token=outcome.mfa_challenge_token,
            available_methods=outcome.available_methods,
            expires_in=outcome.expires_in,
        )
    return _finalize_browser_token_response(response, outcome)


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


@auth_router.post("/google/callback", response_model=BrowserTokenResponse | MfaChallengeResponse)
def google_oidc_callback(
    payload: GoogleCallbackRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> BrowserTokenResponse | MfaChallengeResponse:
    client_ip = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"google_callback:{client_ip}")
    bind_secret = request.cookies.get(_OIDC_BIND_COOKIE_NAME)
    if not bind_secret:
        raise ArthaError(
            code="OIDC_BROWSER_BINDING_MISSING",
            message="Missing Google sign-in browser binding cookie.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    user = complete_google_oidc_user(
        db,
        code=payload.code,
        state=payload.state,
        redirect_uri=payload.redirect_uri,
        browser_binding_hash=_hash_oidc_bind(bind_secret),
    )
    response.delete_cookie(key=_OIDC_BIND_COOKIE_NAME, path="/v1/auth/google")
    outcome = evaluate_login_mfa(
        db,
        user=user,
        auth_method="google",
        mfa_satisfied=False,
        client_ip=client_ip,
        user_agent=request.headers.get("User-Agent"),
    )
    if isinstance(outcome, MfaChallengeResult):
        return MfaChallengeResponse(
            mfa_required=True,
            mfa_challenge_token=outcome.mfa_challenge_token,
            available_methods=outcome.available_methods,
            expires_in=outcome.expires_in,
        )
    return _finalize_browser_token_response(response, outcome)


_ALLOWED_MOBILE_REDIRECT_PREFIXES = (
    "in.artha.mobile://",
    "http://127.0.0.1:3000/auth/google/callback",
    "http://localhost:3000/auth/google/callback",
)


@auth_router.get("/mobile/google/start", response_model=MobileGoogleStartResponse)
def mobile_google_oidc_start(
    request: Request,
    redirect_uri: str = Query(min_length=8, max_length=512),
    db: Session = Depends(get_db),
) -> MobileGoogleStartResponse:
    client_ip = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"google_start:{client_ip}")
    if not redirect_uri.startswith(_ALLOWED_MOBILE_REDIRECT_PREFIXES):
        raise ArthaError(
            code="INVALID_REDIRECT_URI",
            message="Mobile Google sign-in requires an allowlisted mobile or localhost redirect URI.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    bind_secret = secrets.token_urlsafe(32)
    res = start_google_oidc(
        db,
        redirect_uri=redirect_uri,
        browser_binding_hash=_hash_oidc_bind(bind_secret),
        state_prefix="mob_",
    )
    return MobileGoogleStartResponse(**res, binding_secret=bind_secret)


@auth_router.post(
    "/mobile/google/callback",
    response_model=TokenResponse | MfaChallengeResponse,
)
def mobile_google_oidc_callback(
    payload: MobileGoogleCallbackRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse | MfaChallengeResponse:
    client_ip = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"google_callback:{client_ip}")
    if not payload.redirect_uri.startswith(_ALLOWED_MOBILE_REDIRECT_PREFIXES):
        raise ArthaError(
            code="INVALID_REDIRECT_URI",
            message="Mobile Google sign-in requires an allowlisted mobile or localhost redirect URI.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    user = complete_google_oidc_user(
        db,
        code=payload.code,
        state=payload.state,
        redirect_uri=payload.redirect_uri,
        browser_binding_hash=_hash_oidc_bind(payload.binding_secret),
    )
    outcome = evaluate_login_mfa(
        db,
        user=user,
        auth_method="google",
        mfa_satisfied=False,
        client_ip=client_ip,
        user_agent=request.headers.get("User-Agent"),
    )
    if isinstance(outcome, MfaChallengeResult):
        return MfaChallengeResponse(
            mfa_required=True,
            mfa_challenge_token=outcome.mfa_challenge_token,
            available_methods=outcome.available_methods,
            expires_in=outcome.expires_in,
        )
    return outcome


# Separate Native Mobile / Non-Browser Authentication Contract (never used by browser UI)
@auth_router.post("/mobile/login", response_model=TokenResponse | MfaChallengeResponse)
def mobile_login(
    payload: LoginRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse | MfaChallengeResponse:
    client_host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"login:{client_host}:{payload.identifier.lower()}")
    user = verify_password_credentials(db, payload)
    outcome = evaluate_login_mfa(
        db,
        user=user,
        auth_method="pwd",
        mfa_satisfied=False,
        client_ip=client_host,
        user_agent=request.headers.get("User-Agent"),
    )
    if isinstance(outcome, MfaChallengeResult):
        return MfaChallengeResponse(
            mfa_required=True,
            mfa_challenge_token=outcome.mfa_challenge_token,
            available_methods=outcome.available_methods,
            expires_in=outcome.expires_in,
        )
    return outcome


@auth_router.post("/mfa/verify", response_model=BrowserTokenResponse)
def mfa_verify_browser(
    payload: MfaVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> BrowserTokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    tokens = complete_mfa_challenge(
        db,
        mfa_challenge_token=payload.mfa_challenge_token,
        totp_code=payload.totp_code,
        recovery_code=payload.recovery_code,
        client_ip=client_ip,
        user_agent=request.headers.get("User-Agent"),
    )
    return _finalize_browser_token_response(response, tokens)


@auth_router.post("/mobile/mfa/verify", response_model=TokenResponse)
def mfa_verify_mobile(
    payload: MfaVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    return complete_mfa_challenge(
        db,
        mfa_challenge_token=payload.mfa_challenge_token,
        totp_code=payload.totp_code,
        recovery_code=payload.recovery_code,
        client_ip=client_ip,
        user_agent=request.headers.get("User-Agent"),
    )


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


@auth_router.delete("/sessions/{session_id}")
def revoke_session_endpoint(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    count = revoke_session_by_id(
        db,
        user=current_user,
        session_id=session_id,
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


@auth_router.post("/passkeys/register/options", response_model=PasskeyChallengeResponse)
def passkey_register_options(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PasskeyChallengeResponse:
    client_ip = request.client.host if request.client else None
    res = start_passkey_registration(db, user=current_user, client_ip=client_ip)
    return PasskeyChallengeResponse(**res)


@auth_router.post("/passkeys/register/verify", response_model=PasskeySummaryResponse)
def passkey_register_verify(
    payload: PasskeyRegisterVerifyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PasskeySummaryResponse:
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")
    pk = finish_passkey_registration(
        db,
        user=current_user,
        challenge_id=payload.challenge_id,
        credential=payload.credential,
        device_name=payload.device_name,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return PasskeySummaryResponse.model_validate(pk)


@auth_router.post("/passkeys/authenticate/options", response_model=PasskeyChallengeResponse)
def passkey_authenticate_options(
    request: Request,
    payload: PasskeyAuthOptionsRequest | None = None,
    db: Session = Depends(get_db),
) -> PasskeyChallengeResponse:
    client_ip = request.client.host if request.client else "unknown"
    res = start_passkey_authentication(
        db,
        identifier=payload.identifier if payload else None,
        client_ip=client_ip,
    )
    return PasskeyChallengeResponse(**res)


@auth_router.post("/passkeys/authenticate/verify", response_model=BrowserTokenResponse)
def passkey_authenticate_verify(
    payload: PasskeyAuthVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> BrowserTokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    tokens = finish_passkey_authentication(
        db,
        challenge_id=payload.challenge_id,
        credential=payload.credential,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return _finalize_browser_token_response(response, tokens)


@auth_router.post("/mobile/passkeys/authenticate/verify", response_model=TokenResponse)
def mobile_passkey_authenticate_verify(
    payload: PasskeyAuthVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    return finish_passkey_authentication(
        db,
        challenge_id=payload.challenge_id,
        credential=payload.credential,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@auth_router.get("/passkeys", response_model=list[PasskeySummaryResponse])
def get_passkeys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PasskeySummaryResponse]:
    return [PasskeySummaryResponse.model_validate(p) for p in list_user_passkeys(db, user=current_user)]


@auth_router.patch("/passkeys/{passkey_id}", response_model=PasskeySummaryResponse)
def patch_passkey(
    passkey_id: uuid.UUID,
    payload: PasskeyRenameRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PasskeySummaryResponse:
    pk = rename_user_passkey(db, user=current_user, passkey_id=passkey_id, device_name=payload.device_name)
    return PasskeySummaryResponse.model_validate(pk)


@auth_router.delete("/passkeys/{passkey_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_passkey(
    passkey_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    _fresh: User = Depends(require_fresh_auth()),
    db: Session = Depends(get_db),
) -> Response:
    revoke_user_passkey(db, user=current_user, passkey_id=passkey_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@auth_router.get("/totp/status", response_model=TotpStatusResponse)
def totp_status_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TotpStatusResponse:
    return TotpStatusResponse(**get_totp_status(db, user=current_user))  # type: ignore[arg-type]


@auth_router.post("/totp/enroll/start", response_model=TotpEnrollStartResponse)
def totp_enroll_start_endpoint(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TotpEnrollStartResponse:
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")
    return TotpEnrollStartResponse(
        **start_totp_enrollment(db, user=current_user, client_ip=client_ip, user_agent=user_agent)
    )


@auth_router.post("/totp/enroll/confirm", response_model=TotpStatusResponse)
def totp_enroll_confirm_endpoint(
    payload: TotpCodeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TotpStatusResponse:
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")
    res = confirm_totp_enrollment(
        db, user=current_user, code=payload.code, client_ip=client_ip, user_agent=user_agent
    )
    return TotpStatusResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/totp/verify", response_model=TotpVerifyResponse)
def totp_verify_endpoint(
    payload: TotpCodeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TotpVerifyResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    ok = verify_totp_for_user(
        db, user=current_user, code=payload.code, client_ip=client_ip, user_agent=user_agent
    )
    return TotpVerifyResponse(verified=ok)


@auth_router.post("/totp/disable", response_model=TotpStatusResponse)
def totp_disable_endpoint(
    payload: TotpReauthRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    _fresh: User = Depends(require_fresh_auth()),
    db: Session = Depends(get_db),
) -> TotpStatusResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    res = disable_totp_factor(
        db,
        user=current_user,
        current_password=payload.current_password,
        totp_code=payload.totp_code,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return TotpStatusResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/totp/reset", response_model=TotpEnrollStartResponse)
def totp_reset_endpoint(
    payload: TotpReauthRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    _fresh: User = Depends(require_fresh_auth()),
    db: Session = Depends(get_db),
) -> TotpEnrollStartResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    return TotpEnrollStartResponse(
        **reset_totp_factor(
            db,
            user=current_user,
            current_password=payload.current_password,
            totp_code=payload.totp_code,
            client_ip=client_ip,
            user_agent=user_agent,
        )
    )


@auth_router.get("/recovery/codes/status", response_model=RecoveryCodesStatusResponse)
def recovery_codes_status_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryCodesStatusResponse:
    return RecoveryCodesStatusResponse(**get_recovery_codes_status(db, user=current_user))  # type: ignore[arg-type]


@auth_router.post("/recovery/codes/generate", response_model=RecoveryCodesGeneratedResponse)
def recovery_codes_generate_endpoint(
    request: Request,
    payload: TotpReauthRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryCodesGeneratedResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    res = generate_recovery_codes(
        db,
        user=current_user,
        require_reauth=False,
        current_password=payload.current_password if payload else None,
        totp_code=payload.totp_code if payload else None,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return RecoveryCodesGeneratedResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/recovery/codes/regenerate", response_model=RecoveryCodesGeneratedResponse)
def recovery_codes_regenerate_endpoint(
    payload: TotpReauthRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    _fresh: User = Depends(require_fresh_auth()),
    db: Session = Depends(get_db),
) -> RecoveryCodesGeneratedResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    res = generate_recovery_codes(
        db,
        user=current_user,
        require_reauth=True,
        current_password=payload.current_password,
        totp_code=payload.totp_code,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return RecoveryCodesGeneratedResponse(**res)  # type: ignore[arg-type]


@auth_router.post("/recovery/verify-code", response_model=BrowserTokenResponse)
def recovery_verify_code_endpoint(
    payload: RecoveryAccountVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> BrowserTokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    tokens = recover_account_with_code(
        db,
        identifier=payload.identifier,
        password=payload.password,
        recovery_code=payload.recovery_code,
        revoke_lost_passkeys=payload.revoke_lost_passkeys,
        reset_totp=payload.reset_totp,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return _finalize_browser_token_response(response, tokens)


@auth_router.post("/mobile/recovery/verify-code", response_model=TokenResponse)
def mobile_recovery_verify_code_endpoint(
    payload: RecoveryAccountVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    return recover_account_with_code(
        db,
        identifier=payload.identifier,
        password=payload.password,
        recovery_code=payload.recovery_code,
        revoke_lost_passkeys=payload.revoke_lost_passkeys,
        reset_totp=payload.reset_totp,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@auth_router.post("/recovery/admin-reset", response_model=AdminMfaResetResponse)
def recovery_admin_reset_endpoint(
    payload: AdminMfaResetRequest,
    request: Request,
    admin_user: User = Depends(require_roles("admin")),
    _fresh: User = Depends(require_fresh_auth()),
    db: Session = Depends(get_db),
) -> AdminMfaResetResponse:
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("User-Agent")
    res = admin_reset_user_mfa(
        db,
        admin_user=admin_user,
        target_user_id=payload.target_user_id,
        revoke_passkeys=payload.revoke_passkeys,
        disable_totp=payload.disable_totp,
        revoke_recovery_codes=payload.revoke_recovery_codes,
        reason=payload.reason,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return AdminMfaResetResponse(**res)  # type: ignore[arg-type]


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
