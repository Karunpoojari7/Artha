"""Security tests for Phase 1 multi-method authentication (OTP, Google OIDC PKCE, Sessions, Setup)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from app.core import database as db_module
from app.core.config import get_settings
from app.core.rate_limit import auth_rate_limiter
from app.models import OidcState, OtpChallenge
from app.modules.artha_guard.google_oidc import complete_google_oidc
from app.modules.artha_guard.providers import (
    clear_mock_deliveries,
    get_last_mock_delivery,
)
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def _reset_auth_limits() -> None:
    auth_rate_limiter.reset()
    clear_mock_deliveries()


def _make_rsa_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def test_email_and_phone_otp_lifecycle_security(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARTHA_OTP_RESEND_COOLDOWN_SECONDS", "45")
    get_settings.cache_clear()

    # 1. Neutral response (anti-enumeration) and OTP never exposed in HTTP response
    resp1 = client.post("/v1/auth/otp/email/request", json={"email": "new.user@artha.local"})
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["status"] == "otp_sent"
    assert "otp" not in str(body1).lower() or "otp_sent" in str(body1)

    delivered = get_last_mock_delivery("email", "new.user@artha.local")
    assert delivered is not None
    otp_code = delivered.last_code_for_test
    assert len(otp_code) == 6
    assert otp_code not in resp1.text

    # 2. Resend cooldown enforced
    cooldown_resp = client.post(
        "/v1/auth/otp/email/request", json={"email": "new.user@artha.local"}
    )
    assert cooldown_resp.status_code == 429

    # 3. Invalid OTP rejected
    bad_resp = client.post(
        "/v1/auth/otp/email/verify",
        json={"email": "new.user@artha.local", "code": "000000" if otp_code != "000000" else "999999"},
    )
    assert bad_resp.status_code == 401

    # 4. Valid OTP issues tokens and marks email_verified=True
    ok_resp = client.post(
        "/v1/auth/otp/email/verify",
        json={"email": "new.user@artha.local", "code": otp_code},
    )
    assert ok_resp.status_code == 200
    tokens = ok_resp.json()
    assert "access_token" in tokens and "refresh_token" in tokens

    # 5. Replay / reused OTP rejected
    replay_resp = client.post(
        "/v1/auth/otp/email/verify",
        json={"email": "new.user@artha.local", "code": otp_code},
    )
    assert replay_resp.status_code == 401

    # 6. Mobile +91 default normalization and verification
    phone_req = client.post("/v1/auth/otp/phone/request", json={"phone": "9876543210"})
    assert phone_req.status_code == 200
    phone_delivery = get_last_mock_delivery("phone", "+919876543210")
    assert phone_delivery is not None
    assert phone_delivery.last_code_for_test not in phone_req.text

    phone_ok = client.post(
        "/v1/auth/otp/phone/verify",
        json={"phone": "9876543210", "code": phone_delivery.last_code_for_test},
    )
    assert phone_ok.status_code == 200


def test_otp_expired_and_brute_force_lockout(client: TestClient) -> None:
    req = client.post("/v1/auth/otp/email/request", json={"email": "brute@artha.local"})
    assert req.status_code == 200
    code = get_last_mock_delivery("email", "brute@artha.local").last_code_for_test  # type: ignore[union-attr]
    wrong = "111111" if code != "111111" else "222222"

    for _ in range(4):
        r = client.post("/v1/auth/otp/email/verify", json={"email": "brute@artha.local", "code": wrong})
        assert r.status_code == 401
    # 5th failed attempt triggers OTP_MAX_ATTEMPTS (429)
    r5 = client.post("/v1/auth/otp/email/verify", json={"email": "brute@artha.local", "code": wrong})
    assert r5.status_code == 429

    # Even valid code fails after lockout
    r_after = client.post("/v1/auth/otp/email/verify", json={"email": "brute@artha.local", "code": code})
    assert r_after.status_code == 429

    # Expired OTP check
    auth_rate_limiter.reset()
    req2 = client.post("/v1/auth/otp/email/request", json={"email": "expired@artha.local"})
    assert req2.status_code == 200
    code2 = get_last_mock_delivery("email", "expired@artha.local").last_code_for_test  # type: ignore[union-attr]
    with db_module.SessionLocal() as db:
        ch = db.query(OtpChallenge).filter(OtpChallenge.identifier == "expired@artha.local").one()
        ch.expires_at = datetime.now(UTC) - timedelta(seconds=5)
        db.commit()
    exp_resp = client.post("/v1/auth/otp/email/verify", json={"email": "expired@artha.local", "code": code2})
    assert exp_resp.status_code == 401
    assert exp_resp.json()["error"]["code"] == "OTP_EXPIRED"


def test_google_oidc_pkce_security_validations(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARTHA_GOOGLE_CLIENT_ID", "artha-test-client.apps.googleusercontent.com")
    monkeypatch.setenv(
        "ARTHA_GOOGLE_REDIRECT_URIS", "http://localhost:3000/auth/google/callback"
    )
    get_settings.cache_clear()

    # Invalid redirect URI rejected
    bad_redir = client.get(
        "/v1/auth/google/start?redirect_uri=https://evil.attacker.tld/cb"
    )
    assert bad_redir.status_code == 400

    start = client.get(
        "/v1/auth/google/start?redirect_uri=http://localhost:3000/auth/google/callback"
    )
    assert start.status_code == 200
    state = start.json()["state"]
    assert "code_challenge_method=S256" in start.json()["authorization_url"]

    priv, pub = _make_rsa_keypair()
    with db_module.SessionLocal() as db:
        st_row = db.get(OidcState, state)
        assert st_row is not None
        nonce = st_row.nonce

    now = datetime.now(UTC)
    base_claims = {
        "sub": "google-sub-123",
        "email": "oidc.user@artha.local",
        "email_verified": True,
        "name": "OIDC User",
        "iss": "https://accounts.google.com",
        "aud": "artha-test-client.apps.googleusercontent.com",
        "nonce": nonce,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp()),
    }

    # State mismatch
    bad_state = client.post(
        "/v1/auth/google/callback",
        json={
            "code": "auth-code",
            "state": "wrong-state-value",
            "redirect_uri": "http://localhost:3000/auth/google/callback",
        },
    )
    assert bad_state.status_code == 401

    # Invalid nonce, issuer, audience, expired token
    with db_module.SessionLocal() as db:
        for field, bad_val, exp_code in [
            ("nonce", "wrong-nonce", "OIDC_NONCE_MISMATCH"),
            ("iss", "https://evil-issuer.example", "OIDC_INVALID_ISSUER"),
            ("aud", "other-client-id", "OIDC_INVALID_AUDIENCE"),
            ("exp", int((now - timedelta(minutes=5)).timestamp()), "OIDC_TOKEN_EXPIRED"),
        ]:
            # Create fresh state for each negative check
            s = f"st-{field}"
            db.add(
                OidcState(
                    state=s,
                    nonce=nonce,
                    code_verifier="verifier-123",
                    redirect_uri="http://localhost:3000/auth/google/callback",
                    expires_at=now + timedelta(minutes=5),
                )
            )
            db.commit()
            claims = {**base_claims, field: bad_val}
            tok = jwt.encode(claims, priv, algorithm="RS256")
            with pytest.raises(Exception) as exc_info:
                complete_google_oidc(
                    db,
                    code="code-1",
                    state=s,
                    redirect_uri="http://localhost:3000/auth/google/callback",
                    id_token_override=tok,
                    signing_key_override=pub,
                )
            assert getattr(exc_info.value, "code", "") == exp_code

        # Valid OIDC completion
        valid_tok = jwt.encode(base_claims, priv, algorithm="RS256")
        tokens = complete_google_oidc(
            db,
            code="code-ok",
            state=state,
            redirect_uri="http://localhost:3000/auth/google/callback",
            id_token_override=valid_tok,
            signing_key_override=pub,
        )
        assert tokens.access_token

        # Replay of same state fails
        with pytest.raises(Exception) as exc_replay:
            complete_google_oidc(
                db,
                code="code-ok",
                state=state,
                redirect_uri="http://localhost:3000/auth/google/callback",
                id_token_override=valid_tok,
                signing_key_override=pub,
            )
        assert getattr(exc_replay.value, "code", "") == "OIDC_STATE_MISMATCH"


def test_account_setup_onboarding_and_session_revocation(client: TestClient) -> None:
    req = client.post("/v1/auth/otp/email/request", json={"email": "setup.user@artha.local"})
    assert req.status_code == 200
    code = get_last_mock_delivery("email", "setup.user@artha.local").last_code_for_test  # type: ignore[union-attr]
    ver = client.post("/v1/auth/otp/email/verify", json={"email": "setup.user@artha.local", "code": code})
    assert ver.status_code == 200
    access = ver.json()["access_token"]
    refresh = ver.json()["refresh_token"]

    # Terms acceptance required
    bad_setup = client.post(
        "/v1/auth/setup",
        headers={"Authorization": f"Bearer {access}"},
        json={"display_name": "Karun", "accept_terms": False},
    )
    assert bad_setup.status_code == 422

    ok_setup = client.post(
        "/v1/auth/setup",
        headers={"Authorization": f"Bearer {access}"},
        json={
            "display_name": "Karun Poojari",
            "accept_terms": True,
            "terms_version": "2026-v1",
            "security_alerts_enabled": True,
        },
    )
    assert ok_setup.status_code == 200
    assert ok_setup.json()["terms_accepted_version"] == "2026-v1"

    sessions = client.get("/v1/auth/sessions", headers={"Authorization": f"Bearer {access}"})
    assert sessions.status_code == 200
    assert len(sessions.json()) == 1

    rev = client.post(
        "/v1/auth/sessions/revoke",
        headers={"Authorization": f"Bearer {access}"},
        json={"revoke_all": True},
    )
    assert rev.status_code == 200
    assert rev.json()["revoked_count"] >= 1

    # Refresh after revocation fails
    ref_after = client.post("/v1/auth/refresh", json={"refresh_token": refresh})
    assert ref_after.status_code == 401
