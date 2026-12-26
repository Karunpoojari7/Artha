"""Google OpenID Connect (Authorization Code + PKCE) authentication service."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.models import ExternalIdentity, OidcState, User
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.schemas import TokenResponse
from app.modules.artha_guard.service import _issue_session_tokens

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def start_google_oidc(
    db: Session,
    *,
    redirect_uri: str,
    browser_binding_hash: str | None = None,
    state_prefix: str = "",
) -> dict[str, str]:
    """Initiate Google OIDC Authorization Code Flow with PKCE, state, and nonce."""
    settings = get_settings()
    if redirect_uri not in settings.google_redirect_uri_list:
        raise ArthaError(
            code="INVALID_REDIRECT_URI",
            message="The requested redirect URI is not allowlisted.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if not settings.google_client_id:
        raise ArthaError(
            code="GOOGLE_OIDC_NOT_CONFIGURED",
            message="Google Sign-In is not configured on this server.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    state = f"{state_prefix}{secrets.token_urlsafe(32)}"
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    now = datetime.now(UTC)

    db.add(
        OidcState(
            state=state,
            nonce=nonce,
            code_verifier=verifier,
            redirect_uri=redirect_uri,
            browser_binding_hash=browser_binding_hash,
            expires_at=now + timedelta(minutes=10),
        )
    )
    db.commit()

    params = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": _pkce_challenge(verifier),
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    return {
        "authorization_url": f"{GOOGLE_AUTH_URL}?{params}",
        "state": state,
    }


def _verify_google_id_token(
    id_token: str,
    *,
    expected_nonce: str,
    signing_key: object | None = None,
) -> dict[str, object]:
    """Verify Google OIDC ID token signature, issuer, audience, expiry, and nonce."""
    settings = get_settings()
    if not settings.google_client_id:
        raise ArthaError(
            code="GOOGLE_OIDC_NOT_CONFIGURED",
            message="Google Sign-In is not configured on this server.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    try:
        key = signing_key
        if key is None:
            jwk_client = jwt.PyJWKClient(settings.google_jwks_url)
            key = jwk_client.get_signing_key_from_jwt(id_token).key

        payload = jwt.decode(
            id_token,
            key=key,  # type: ignore[arg-type]
            algorithms=["RS256"],
            audience=settings.google_client_id,
            issuer=[settings.google_issuer, "accounts.google.com"],
            options={"require": ["sub", "iss", "aud", "exp", "iat", "nonce"]},
        )
    except jwt.ExpiredSignatureError:
        raise ArthaError(
            code="OIDC_TOKEN_EXPIRED",
            message="Google identity token has expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from None
    except jwt.InvalidAudienceError:
        raise ArthaError(
            code="OIDC_INVALID_AUDIENCE",
            message="Google identity token audience mismatch.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from None
    except jwt.InvalidIssuerError:
        raise ArthaError(
            code="OIDC_INVALID_ISSUER",
            message="Google identity token issuer mismatch.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from None
    except jwt.PyJWTError:
        raise ArthaError(
            code="OIDC_INVALID_TOKEN",
            message="Google identity token verification failed.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from None

    token_nonce = str(payload.get("nonce", ""))
    if not hmac.compare_digest(token_nonce, expected_nonce):
        raise ArthaError(
            code="OIDC_NONCE_MISMATCH",
            message="Google identity token nonce validation failed.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return payload


def complete_google_oidc_user(
    db: Session,
    *,
    code: str,
    state: str,
    redirect_uri: str,
    browser_binding_hash: str | None = None,
    id_token_override: str | None = None,
    signing_key_override: object | None = None,
) -> User:
    """Validate OIDC state/PKCE/ID-token, map verified Google identity, and return User."""
    settings = get_settings()
    if redirect_uri not in settings.google_redirect_uri_list:
        raise ArthaError(
            code="INVALID_REDIRECT_URI",
            message="The requested redirect URI is not allowlisted.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    oidc_state = db.get(OidcState, state)
    now = datetime.now(UTC)
    if (
        oidc_state is None
        or oidc_state.consumed_at is not None
        or _as_utc(oidc_state.expires_at) <= now
        or oidc_state.redirect_uri != redirect_uri
        or (
            oidc_state.browser_binding_hash is not None
            and (
                browser_binding_hash is None
                or not hmac.compare_digest(oidc_state.browser_binding_hash, browser_binding_hash)
            )
        )
    ):
        record_audit_event(
            db,
            actor_id=None,
            action="auth.google_oidc_failed",
            resource_type="oidc_state",
            metadata={"reason": "state_or_binding_mismatch"},
        )
        db.commit()
        raise ArthaError(
            code="OIDC_STATE_MISMATCH",
            message="Invalid or expired Google sign-in state.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Atomic single-use state consumption
    consume_res = db.execute(
        update(OidcState)
        .where(
            OidcState.state == state,
            OidcState.consumed_at.is_(None),
            OidcState.expires_at > now,
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    if (consume_res.rowcount or 0) != 1:
        db.rollback()
        raise ArthaError(
            code="OIDC_STATE_MISMATCH",
            message="Invalid or expired Google sign-in state.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    raw_id_token = id_token_override
    if raw_id_token is None:
        try:
            resp = httpx.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret.get_secret_value(),
                    "code": code,
                    "code_verifier": oidc_state.code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                },
                timeout=8.0,
            )
            if resp.status_code != 200:
                raise ArthaError(
                    code="OIDC_EXCHANGE_FAILED",
                    message="Google authorization code exchange failed.",
                    status_code=status.HTTP_401_UNAUTHORIZED,
                )
            raw_id_token = str(resp.json().get("id_token", ""))
        except httpx.HTTPError:
            raise ArthaError(
                code="OIDC_EXCHANGE_FAILED",
                message="Unable to reach Google identity provider.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from None

    claims = _verify_google_id_token(
        raw_id_token,
        expected_nonce=oidc_state.nonce,
        signing_key=signing_key_override,
    )
    sub = str(claims["sub"])
    email = str(claims.get("email", "")).strip().lower() or None
    email_verified = bool(claims.get("email_verified", False))
    name = str(claims.get("name", "")).strip() or None

    ext = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.provider == "google",
            ExternalIdentity.provider_subject == sub,
        )
    )

    if ext is not None:
        user = db.get(User, ext.user_id)
        if user is None or user.status != "active":
            db.commit()
            raise ArthaError(
                code="ACCOUNT_DISABLED",
                message="This account is currently disabled.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        ext.last_login_at = now
    else:
        # Only link to an existing user if BOTH Google and the existing ARTHA user have verified email
        user = None
        if email and email_verified:
            candidate = db.scalar(select(User).where(User.email == email))
            if candidate is not None and candidate.email_verified:
                user = candidate
        if user is None:
            user = User(
                email=email if email_verified else None,
                display_name=name,
                password_hash=None,
                role="customer",
                status="active",
                email_verified=email_verified,
                preferences={},
            )
            db.add(user)
            db.flush()

        db.add(
            ExternalIdentity(
                user_id=user.id,
                provider="google",
                provider_subject=sub,
                email=email,
                email_verified=email_verified,
                last_login_at=now,
            )
        )

    record_audit_event(
        db,
        actor_id=user.id,
        action="auth.google_oidc_login",
        resource_type="user",
        resource_id=str(user.id),
        metadata={"provider": "google"},
    )
    db.commit()
    return user


def complete_google_oidc(
    db: Session,
    *,
    code: str,
    state: str,
    redirect_uri: str,
    browser_binding_hash: str | None = None,
    id_token_override: str | None = None,
    signing_key_override: object | None = None,
) -> TokenResponse:
    """Validate OIDC state/PKCE/ID-token, map verified Google identity, and issue ARTHA session."""
    user = complete_google_oidc_user(
        db,
        code=code,
        state=state,
        redirect_uri=redirect_uri,
        browser_binding_hash=browser_binding_hash,
        id_token_override=id_token_override,
        signing_key_override=signing_key_override,
    )
    tokens, _ = _issue_session_tokens(db, user=user, amr=["google"])
    db.commit()
    return tokens
