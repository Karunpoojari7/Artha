"""Final Phase 1 security verification tests: OIDC cookie binding, IP pinning, OTP concurrency, Redis & PG16."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core import database as db_module
from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import DistributedRateLimiter, auth_rate_limiter
from app.models import OidcState, User
from app.modules.artha_guard.google_oidc import complete_google_oidc
from app.modules.artha_guard.otp_service import request_otp, verify_otp
from app.modules.artha_guard.providers import (
    WebhookOTPProvider,
    clear_mock_deliveries,
    get_last_mock_delivery,
)


@pytest.fixture(autouse=True)
def _reset_limits() -> None:
    auth_rate_limiter.reset()
    clear_mock_deliveries()


def test_oidc_cookie_binding_and_account_substitution_protection(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARTHA_GOOGLE_CLIENT_ID", "artha-test-client.apps.googleusercontent.com")
    monkeypatch.setenv("ARTHA_GOOGLE_REDIRECT_URIS", "http://localhost:3000/auth/google/callback")
    get_settings.cache_clear()

    start = client.get(
        "/v1/auth/google/start?redirect_uri=http://localhost:3000/auth/google/callback"
    )
    assert start.status_code == 200
    assert "artha_oidc_bind" in start.cookies
    state = start.json()["state"]

    # Missing artha_oidc_bind cookie -> rejected (login-CSRF defense)
    client.cookies.clear()
    missing_bind = client.post(
        "/v1/auth/google/callback",
        json={
            "code": "code-1",
            "state": state,
            "redirect_uri": "http://localhost:3000/auth/google/callback",
        },
    )
    assert missing_bind.status_code == 401
    assert missing_bind.json()["error"]["code"] == "OIDC_BROWSER_BINDING_MISSING"

    # Unverified Google email must NEVER merge into an existing verified user account
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub = priv.public_key()
    now = datetime.now(UTC)

    with db_module.SessionLocal() as db:
        existing_user = User(
            email="victim@artha.local",
            email_verified=True,
            role="customer",
            status="active",
            preferences={},
        )
        db.add(existing_user)
        db.flush()
        db.add(
            OidcState(
                state="st-sub-test",
                nonce="nonce-sub",
                code_verifier="verifier-sub",
                redirect_uri="http://localhost:3000/auth/google/callback",
                browser_binding_hash="hash-sub",
                expires_at=now + timedelta(minutes=5),
            )
        )
        db.commit()

        unverified_tok = jwt.encode(
            {
                "sub": "google-attacker-999",
                "email": "victim@artha.local",
                "email_verified": False,
                "iss": "https://accounts.google.com",
                "aud": "artha-test-client.apps.googleusercontent.com",
                "nonce": "nonce-sub",
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(minutes=5)).timestamp()),
            },
            priv,
            algorithm="RS256",
        )
        complete_google_oidc(
            db,
            code="c1",
            state="st-sub-test",
            redirect_uri="http://localhost:3000/auth/google/callback",
            browser_binding_hash="hash-sub",
            id_token_override=unverified_tok,
            signing_key_override=pub,
        )
        users_with_email = db.query(User).filter(User.email == "victim@artha.local").all()
        assert len(users_with_email) == 1
        assert users_with_email[0].id == existing_user.id


def test_webhook_dns_rebinding_ip_pinning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTHA_OTP_WEBHOOK_ALLOWED_HOSTS", "sms.trusted.example")
    get_settings.cache_clear()

    import socket

    # Simulate public DNS resolution
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, type=None: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )

    captured: dict[str, object] = {}

    def _fake_post(url: str, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(httpx, "post", _fake_post)

    provider = WebhookOTPProvider(
        endpoint_url="https://sms.trusted.example/v1/send",
        api_key="test-key",
        channel="phone",
    )
    provider.send_otp(recipient="+919876543210", otp_code="654321", ttl_seconds=300)

    assert captured["url"] == "https://93.184.216.34:443/v1/send"
    kwargs = captured["kwargs"]
    assert isinstance(kwargs, dict)
    assert kwargs["headers"]["Host"] == "sms.trusted.example"
    assert kwargs["extensions"] == {"sni_hostname": "sms.trusted.example"}
    assert kwargs["follow_redirects"] is False
    assert kwargs["verify"] is True


def test_browser_client_hides_refresh_token_in_json(client: TestClient) -> None:
    client.post(
        "/v1/auth/register",
        json={"email": "browser.user@artha.local", "password": "StrongPassword!123"},
    )

    # 1. Browser login WITHOUT X-ARTHA-Client must NEVER return refresh_token in JSON
    no_hdr = client.post(
        "/v1/auth/login",
        json={"identifier": "browser.user@artha.local", "password": "StrongPassword!123"},
    )
    assert no_hdr.status_code == 200
    assert "refresh_token" not in no_hdr.json()
    assert "artha_refresh_token" in no_hdr.cookies
    assert "artha_csrf_token" in no_hdr.cookies

    # 2. Browser login WITH forged X-ARTHA-Client: mobile must STILL NOT return refresh_token
    forged_hdr = client.post(
        "/v1/auth/login",
        headers={"X-ARTHA-Client": "mobile"},
        json={"identifier": "browser.user@artha.local", "password": "StrongPassword!123"},
    )
    assert forged_hdr.status_code == 200
    assert "refresh_token" not in forged_hdr.json()

    # 3. Browser login WITH modified X-ARTHA-Client: native-app must STILL NOT return refresh_token
    mod_hdr = client.post(
        "/v1/auth/login",
        headers={"X-ARTHA-Client": "native-app"},
        json={"identifier": "browser.user@artha.local", "password": "StrongPassword!123"},
    )
    assert mod_hdr.status_code == 200
    assert "refresh_token" not in mod_hdr.json()

    # 4. Browser refresh WITHOUT X-ARTHA-Client (using HttpOnly cookie + CSRF)
    csrf = mod_hdr.cookies["artha_csrf_token"]
    old_cookie_refresh = mod_hdr.cookies["artha_refresh_token"]
    ref_no_hdr = client.post("/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert ref_no_hdr.status_code == 200
    assert "refresh_token" not in ref_no_hdr.json()
    new_cookie_refresh = ref_no_hdr.cookies["artha_refresh_token"]
    assert new_cookie_refresh != old_cookie_refresh

    # 5. Browser refresh WITH wrong X-ARTHA-Client: mobile still hides JSON refresh_token
    csrf2 = ref_no_hdr.cookies["artha_csrf_token"]
    ref_wrong_hdr = client.post(
        "/v1/auth/refresh",
        headers={"X-ARTHA-Client": "mobile", "X-CSRF-Token": csrf2},
    )
    assert ref_wrong_hdr.status_code == 200
    assert "refresh_token" not in ref_wrong_hdr.json()

    # 6. Browser logout clears cookies and revokes session
    csrf3 = ref_wrong_hdr.cookies["artha_csrf_token"]
    logout_resp = client.post("/v1/auth/logout", headers={"X-CSRF-Token": csrf3})
    assert logout_resp.status_code == 204
    ref_after_logout = client.post("/v1/auth/refresh", headers={"X-CSRF-Token": csrf3})
    assert ref_after_logout.status_code == 401

    # 7. Native mobile contract (/v1/auth/mobile/*) returns refresh_token + rotation + reuse detection
    mob_login = client.post(
        "/v1/auth/mobile/login",
        json={"identifier": "browser.user@artha.local", "password": "StrongPassword!123"},
    )
    assert mob_login.status_code == 200
    mob_tokens = mob_login.json()
    assert mob_tokens["refresh_token"]
    assert "artha_refresh_token" not in mob_login.cookies

    mob_rot = client.post(
        "/v1/auth/mobile/refresh", json={"refresh_token": mob_tokens["refresh_token"]}
    )
    assert mob_rot.status_code == 200
    assert mob_rot.json()["refresh_token"] != mob_tokens["refresh_token"]

    # Reuse old mobile refresh token triggers reuse detection
    mob_reuse = client.post(
        "/v1/auth/mobile/refresh", json={"refresh_token": mob_tokens["refresh_token"]}
    )
    assert mob_reuse.status_code == 401
    assert mob_reuse.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"


def test_otp_concurrent_verification_single_use(client: TestClient) -> None:
    req = client.post("/v1/auth/otp/email/request", json={"email": "race@artha.local"})
    assert req.status_code == 200
    code = get_last_mock_delivery("email", "race@artha.local").last_code_for_test  # type: ignore[union-attr]

    def _attempt() -> int:
        with db_module.SessionLocal() as db:
            try:
                verify_otp(db, channel="email", raw_identifier="race@artha.local", otp_code=code, client_ip="127.0.0.1")
                return 200
            except ArthaError as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: _attempt(), range(4)))

    assert results.count(200) == 1
    assert results.count(401) == 3


def test_production_rate_limiter_rejects_local_fallback_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ARTHA_ENV", "production")
    monkeypatch.setenv("ARTHA_ALLOW_LOCAL_RATE_LIMIT_FALLBACK", "true")
    monkeypatch.delenv("ARTHA_REDIS_URL", raising=False)
    limiter = DistributedRateLimiter(max_requests=5, window_seconds=60)
    with pytest.raises(ArthaError) as exc:
        limiter.check("login:10.0.0.5:user")
    assert exc.value.status_code == 503


def test_live_redis_rate_limiter_if_available(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_url = os.getenv("ARTHA_LIVE_REDIS_URL", "redis://127.0.0.1:6379/0")
    import redis  # type: ignore[import-untyped]

    r = redis.Redis.from_url(redis_url, socket_connect_timeout=1.0)
    try:
        r.ping()
    except (OSError, redis.exceptions.RedisError):
        pytest.skip("Live Redis not reachable on localhost:6379")

    monkeypatch.setenv("ARTHA_ENV", "production")
    monkeypatch.setenv("ARTHA_REDIS_URL", redis_url)

    worker_a = DistributedRateLimiter(max_requests=3, window_seconds=60)
    worker_b = DistributedRateLimiter(max_requests=3, window_seconds=60)
    key = "phase1-test-multiworker"
    r.delete(f"artha:ratelimit:{key}")

    worker_a.check(key)
    worker_b.check(key)
    worker_a.check(key)
    with pytest.raises(ArthaError) as exc:
        worker_b.check(key)
    assert exc.value.status_code == 429
    r.delete(f"artha:ratelimit:{key}")


def test_live_postgres_otp_and_refresh_if_configured() -> None:
    pg_url = os.getenv("ARTHA_LIVE_PG_URL")
    if not pg_url:
        pytest.skip("ARTHA_LIVE_PG_URL not set")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(pg_url)
    PgSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    auth_rate_limiter.reset()
    with PgSession() as db:
        request_otp(db, channel="email", raw_identifier="pg.user@artha.local", client_ip="127.0.0.1")
        code = get_last_mock_delivery("email", "pg.user@artha.local").last_code_for_test  # type: ignore[union-attr]
        tokens = verify_otp(
            db, channel="email", raw_identifier="pg.user@artha.local", otp_code=code, client_ip="127.0.0.1"
        )
        assert tokens.access_token and tokens.refresh_token
    engine.dispose()


def test_production_mock_otp_providers_return_503_provider_not_configured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARTHA_ENV", "production")
    monkeypatch.setenv("ARTHA_JWT_SECRET_KEY", "x" * 64)
    monkeypatch.setenv("ARTHA_OTP_HMAC_SECRET", "y" * 64)
    monkeypatch.setenv("ARTHA_TOTP_ENCRYPTION_KEY", "z" * 64)
    monkeypatch.setenv("ARTHA_SMS_PROVIDER", "mock")
    monkeypatch.setenv("ARTHA_EMAIL_PROVIDER", "mock")
    monkeypatch.setattr(auth_rate_limiter, "check", lambda *_args, **_kwargs: None)
    get_settings.cache_clear()
    try:
        sms_resp = client.post(
            "/v1/auth/otp/phone/request",
            json={"phone": "+919876543210"},
        )
        assert sms_resp.status_code == 503
        assert sms_resp.json()["error"]["code"] == "PROVIDER_NOT_CONFIGURED"
        assert sms_resp.json()["error"]["message"] == "SMS delivery is unavailable."

        email_resp = client.post(
            "/v1/auth/otp/email/request",
            json={"email": "analyst@artha.local"},
        )
        assert email_resp.status_code == 503
        assert email_resp.json()["error"]["code"] == "PROVIDER_NOT_CONFIGURED"
        assert email_resp.json()["error"]["message"] == "Email delivery is unavailable."
    finally:
        monkeypatch.delenv("ARTHA_ENV", raising=False)
        get_settings.cache_clear()

