"""Automated tests for MSG91 SMS OTP, Resend Email, and Google OIDC integrations (mocked HTTP)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core import database as db_module
from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import OidcState, User
from app.modules.artha_guard.google_oidc import complete_google_oidc
from app.modules.artha_guard.msg91_service import MSG91Service
from app.modules.artha_guard.resend_service import ResendEmailService
from app.modules.artha_guard.security import decode_access_token, hash_password, verify_password


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_rate_limiter.reset()
    yield
    get_settings.cache_clear()


def _patch_async_client(
    monkeypatch: pytest.MonkeyPatch, handler: httpx.MockTransport | object
) -> None:
    real_async_client = httpx.AsyncClient

    class _PatchedAsyncClient(real_async_client):  # type: ignore[misc, valid-type]
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = handler
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _PatchedAsyncClient)


def test_msg91_send_verify_success_and_invalid_200_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARTHA_SMS_PROVIDER", "msg91")
    monkeypatch.setenv("MSG91_AUTHKEY", "msg91-test-key-secret")
    monkeypatch.setenv("MSG91_TEMPLATE_ID", "tmpl_artha_otp")
    monkeypatch.setenv("MSG91_OTP_EXPIRY", "5")
    monkeypatch.setenv("MSG91_OTP_LENGTH", "6")
    get_settings.cache_clear()

    seen_calls: list[tuple[str, str, dict[str, str]]] = []

    def _transport(request: httpx.Request) -> httpx.Response:
        seen_calls.append(
            (
                request.method,
                request.url.path,
                dict(request.url.params),
            )
        )
        assert request.headers.get("authkey") == "msg91-test-key-secret"
        if request.url.path == "/api/v5/otp":
            return httpx.Response(200, json={"type": "success", "request_id": "req-123"})
        if request.url.path == "/api/v5/otp/verify":
            if request.url.params.get("otp") == "654321":
                return httpx.Response(200, json={"type": "success", "message": "OTP verified"})
            if request.url.params.get("otp") == "000000":
                # MSG91 returns HTTP 200 with type="error" on wrong OTP
                return httpx.Response(200, json={"type": "error", "message": "OTP not match"})
            return httpx.Response(200, json={"type": "error", "message": "OTP expired"})
        return httpx.Response(500, json={"type": "error"})

    _patch_async_client(monkeypatch, httpx.MockTransport(_transport))

    send_resp = client.post("/v1/auth/otp/phone/request", json={"phone": "9876543210"})
    assert send_resp.status_code == 200
    assert send_resp.json()["status"] == "otp_sent"
    assert seen_calls[0][0] == "POST"
    assert seen_calls[0][1] == "/api/v5/otp"
    assert seen_calls[0][2]["mobile"] == "919876543210"
    assert seen_calls[0][2]["template_id"] == "tmpl_artha_otp"

    # Cooldown blocks immediate resend
    resend_resp = client.post("/v1/auth/otp/phone/resend", json={"phone": "9876543210"})
    assert resend_resp.status_code == 429
    assert resend_resp.json()["error"]["code"] == "OTP_RESEND_COOLDOWN"

    # HTTP 200 with type="error" must NOT succeed
    bad_resp = client.post(
        "/v1/auth/otp/phone/verify", json={"phone": "9876543210", "code": "000000"}
    )
    assert bad_resp.status_code == 401
    assert bad_resp.json()["error"]["code"] == "INVALID_OTP"

    # Expired OTP message from MSG91 maps to OTP_EXPIRED
    exp_resp = client.post(
        "/v1/auth/otp/phone/verify", json={"phone": "9876543210", "code": "111111"}
    )
    assert exp_resp.status_code == 401
    assert exp_resp.json()["error"]["code"] == "OTP_EXPIRED"

    # Valid OTP succeeds and issues session
    ok_resp = client.post(
        "/v1/auth/otp/phone/verify", json={"phone": "9876543210", "code": "654321"}
    )
    assert ok_resp.status_code == 200
    assert "access_token" in ok_resp.json()
    assert "refresh_token" not in ok_resp.json()


def test_msg91_timeout_and_missing_env(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARTHA_SMS_PROVIDER", "msg91")
    monkeypatch.delenv("MSG91_AUTHKEY", raising=False)
    monkeypatch.delenv("ARTHA_MSG91_AUTHKEY", raising=False)
    monkeypatch.delenv("MSG91_TEMPLATE_ID", raising=False)
    monkeypatch.delenv("ARTHA_MSG91_TEMPLATE_ID", raising=False)
    get_settings.cache_clear()

    missing_resp = client.post("/v1/auth/otp/phone/request", json={"phone": "9876543210"})
    assert missing_resp.status_code == 503
    assert missing_resp.json()["error"]["code"] == "PROVIDER_NOT_CONFIGURED"

    monkeypatch.setenv("MSG91_AUTHKEY", "msg91-test-key-secret")
    monkeypatch.setenv("MSG91_TEMPLATE_ID", "tmpl_artha_otp")
    get_settings.cache_clear()

    def _timeout_transport(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out", request=request)

    _patch_async_client(monkeypatch, httpx.MockTransport(_timeout_transport))
    svc = MSG91Service(timeout_seconds=0.1)
    with pytest.raises(ArthaError) as exc:
        asyncio.run(svc.send_otp(phone="+919876543210"))
    assert exc.value.status_code == 504
    assert exc.value.code == "OTP_DELIVERY_FAILED"


def test_resend_email_templates_failure_and_password_reset(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARTHA_EMAIL_PROVIDER", "resend")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("ARTHA_RESEND_API_KEY", raising=False)
    get_settings.cache_clear()

    missing = client.post("/v1/auth/password-reset/request", json={"email": "reset@artha.local"})
    assert missing.status_code == 503
    assert missing.json()["error"]["code"] == "PROVIDER_NOT_CONFIGURED"

    monkeypatch.setenv("RESEND_API_KEY", "re_test_key_123")
    monkeypatch.setenv("EMAIL_FROM", "security@artha.example")
    get_settings.cache_clear()

    captured_emails: list[dict[str, object]] = []

    def _resend_transport(request: httpx.Request) -> httpx.Response:
        import json

        payload = json.loads(request.content.decode("utf-8"))
        captured_emails.append(payload)
        if payload["to"] == ["fail@artha.local"]:
            return httpx.Response(502, json={"message": "upstream failure"})
        return httpx.Response(200, json={"id": "email_123"})

    _patch_async_client(monkeypatch, httpx.MockTransport(_resend_transport))

    # Seed user
    with db_module.SessionLocal() as db:
        u = User(
            email="reset@artha.local",
            password_hash=hash_password("OldPassword!123"),
            role="customer",
            status="active",
            email_verified=True,
        )
        db.add(u)
        db.commit()

    # Password reset request triggers Resend template
    req_resp = client.post("/v1/auth/password-reset/request", json={"email": "reset@artha.local"})
    assert req_resp.status_code == 200
    assert len(captured_emails) == 1
    assert captured_emails[0]["subject"] == "ARTHA Password Reset Code"
    # Extract 6-digit code from mocked outbound text for confirm step
    import re

    match = re.search(r"\b(\d{6})\b", str(captured_emails[0]["text"]))
    assert match is not None
    reset_code = match.group(1)

    confirm_resp = client.post(
        "/v1/auth/password-reset/confirm",
        json={
            "email": "reset@artha.local",
            "code": reset_code,
            "new_password": "NewStrongPassword!999",
        },
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["status"] == "password_reset"

    with db_module.SessionLocal() as db:
        refreshed = db.query(User).filter(User.email == "reset@artha.local").one()
        assert verify_password("NewStrongPassword!999", refreshed.password_hash or "")

    # Security & suspicious login notification templates + failure handling
    svc = ResendEmailService()
    asyncio.run(
        svc.send_suspicious_login_notification(
            to_email="reset@artha.local",
            event_summary="New login from unrecognized device",
            ip_hint="203.0.113.10",
        )
    )
    assert "Suspicious Sign-In Activity" in str(captured_emails[-1]["subject"])

    with pytest.raises(ArthaError) as exc:
        asyncio.run(
            svc.send_security_notification(
                to_email="fail@artha.local",
                event_summary="Password updated",
            )
        )
    assert exc.value.code == "EMAIL_DELIVERY_FAILED"
    assert exc.value.status_code == 503


def test_google_oidc_token_validation_and_unverified_takeover_prevention(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "artha-google-client.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "google-secret-value")
    monkeypatch.setenv("ARTHA_GOOGLE_REDIRECT_URIS", "http://localhost:3000/auth/google/callback")
    get_settings.cache_clear()

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    now = datetime.now(UTC)

    with db_module.SessionLocal() as db:
        existing = User(
            email="victim@artha.local",
            password_hash=hash_password("VictimPass!123"),
            role="analyst",
            status="active",
            email_verified=True,
        )
        db.add(existing)
        db.add(
            OidcState(
                state="state-unverified-1",
                nonce="nonce-1",
                code_verifier="verifier-1",
                redirect_uri="http://localhost:3000/auth/google/callback",
                expires_at=now + timedelta(minutes=5),
            )
        )
        db.add(
            OidcState(
                state="state-invalid-aud-1",
                nonce="nonce-2",
                code_verifier="verifier-2",
                redirect_uri="http://localhost:3000/auth/google/callback",
                expires_at=now + timedelta(minutes=5),
            )
        )
        db.commit()

        # Unverified Google email must NOT link to existing verified victim account
        unverified_jwt = jwt.encode(
            {
                "sub": "google-sub-attacker",
                "iss": "https://accounts.google.com",
                "aud": "artha-google-client.apps.googleusercontent.com",
                "exp": int((now + timedelta(minutes=5)).timestamp()),
                "iat": int(now.timestamp()),
                "nonce": "nonce-1",
                "email": "victim@artha.local",
                "email_verified": False,
            },
            private_key,
            algorithm="RS256",
        )
        tokens = complete_google_oidc(
            db,
            code="code-1",
            state="state-unverified-1",
            redirect_uri="http://localhost:3000/auth/google/callback",
            id_token_override=unverified_jwt,
            signing_key_override=public_key,
        )
        decoded = decode_access_token(tokens.access_token)
        assert decoded["sub"] != str(existing.id)
        assert decoded["role"] == "customer"

        # Invalid audience must be rejected
        bad_aud_jwt = jwt.encode(
            {
                "sub": "google-sub-bad",
                "iss": "https://accounts.google.com",
                "aud": "wrong-client-id",
                "exp": int((now + timedelta(minutes=5)).timestamp()),
                "iat": int(now.timestamp()),
                "nonce": "nonce-2",
                "email": "other@artha.local",
                "email_verified": True,
            },
            private_key,
            algorithm="RS256",
        )
        with pytest.raises(ArthaError) as exc:
            complete_google_oidc(
                db,
                code="code-2",
                state="state-invalid-aud-1",
                redirect_uri="http://localhost:3000/auth/google/callback",
                id_token_override=bad_aud_jwt,
                signing_key_override=public_key,
            )
        assert exc.value.code == "OIDC_INVALID_AUDIENCE"
