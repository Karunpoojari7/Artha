"""Tests for Stage 6 Role-Based MFA enforcement, challenge tokens, step-up, and WebAuthn/TOTP."""

from __future__ import annotations

import secrets
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pyotp
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from tests.test_webauthn_passkeys import (
    _build_assertion_credential,
    _build_registration_credential,
    _make_p256_keypair,
)

from app.core import database as db_module
from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import OidcState, User
from app.modules.artha_guard.mfa_service import complete_mfa_challenge
from app.modules.artha_guard.security import (
    create_access_token,
    create_mfa_challenge_token,
    decode_access_token,
    hash_password,
)
from app.modules.artha_guard.totp_service import confirm_totp_enrollment
from app.modules.artha_guard.webauthn_service import challenge_store


@pytest.fixture(autouse=True)
def _enable_privileged_mfa(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_rate_limiter.reset()
    challenge_store.reset()
    monkeypatch.setenv("ARTHA_ENFORCE_PRIVILEGED_MFA", "true")
    get_settings.cache_clear()


def _seed_user(email: str, password: str, role: str) -> User:
    with db_module.SessionLocal() as db:
        u = User(
            email=email,
            password_hash=hash_password(password),
            role=role,
            status="active",
            email_verified=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        return u


def test_customer_password_and_google_login_compatibility(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_user("cust.mfa@artha.local", "CustMfa!1234", "customer")
    resp = client.post(
        "/v1/auth/login",
        json={"identifier": "cust.mfa@artha.local", "password": "CustMfa!1234"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert "mfa_required" not in body
    claims = decode_access_token(body["access_token"])
    assert claims["amr"] == ["pwd"]
    assert claims["mfa_verified"] is False
    assert claims["mfa_enrollment_required"] is False

    # Customer Google OIDC login without MFA also issues standard session
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "artha-test-google.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "google-secret")
    monkeypatch.setenv("ARTHA_GOOGLE_REDIRECT_URIS", "http://localhost:3000/auth/google/callback")
    get_settings.cache_clear()

    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub = priv.public_key()
    now = datetime.now(UTC)

    start = client.get(
        "/v1/auth/google/start?redirect_uri=http://localhost:3000/auth/google/callback"
    )
    state = start.json()["state"]
    with db_module.SessionLocal() as db:
        row = db.get(OidcState, state)
        assert row is not None
        nonce = row.nonce

    id_tok = jwt.encode(
        {
            "sub": "google-cust-1",
            "iss": "https://accounts.google.com",
            "aud": "artha-test-google.apps.googleusercontent.com",
            "exp": int((now + timedelta(minutes=5)).timestamp()),
            "iat": int(now.timestamp()),
            "nonce": nonce,
            "email": "cust.mfa@artha.local",
            "email_verified": True,
        },
        priv,
        algorithm="RS256",
    )

    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(200, json={"id_token": id_tok}),
    )

    class _FakeJwk:
        def __init__(self, key):
            self.key = key

    monkeypatch.setattr(
        jwt.PyJWKClient,
        "get_signing_key_from_jwt",
        lambda self, token: _FakeJwk(pub),
    )

    cb = client.post(
        "/v1/auth/google/callback",
        json={
            "code": "auth-code-1",
            "state": state,
            "redirect_uri": "http://localhost:3000/auth/google/callback",
        },
    )
    assert cb.status_code == 200
    assert "access_token" in cb.json()


def test_analyst_unenrolled_restricted_and_totp_mfa_challenge_flow(
    client: TestClient,
) -> None:
    analyst = _seed_user("an.mfa@artha.local", "AnalystMfa!123", "analyst")

    # 1. Unenrolled analyst gets restricted session (mfa_enrollment_required=True)
    r1 = client.post(
        "/v1/auth/login",
        json={"identifier": "an.mfa@artha.local", "password": "AnalystMfa!123"},
    )
    assert r1.status_code == 200
    restricted_tok = r1.json()["access_token"]
    r_claims = decode_access_token(restricted_tok)
    assert r_claims["mfa_verified"] is False
    assert r_claims["mfa_enrollment_required"] is True

    # Protected analyst API is blocked with 403 MFA_ENROLLMENT_REQUIRED
    blocked = client.get(
        "/v1/ops/metrics", headers={"Authorization": f"Bearer {restricted_tok}"}
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "MFA_ENROLLMENT_REQUIRED"

    # Account & MFA enrollment endpoints remain accessible
    me = client.get("/v1/users/me", headers={"Authorization": f"Bearer {restricted_tok}"})
    assert me.status_code == 200
    secret = client.post(
        "/v1/auth/totp/enroll/start",
        headers={"Authorization": f"Bearer {restricted_tok}"},
    ).json()["manual_entry_key"]
    totp = pyotp.TOTP(secret, interval=30)
    t_now = int(time.time())
    with db_module.SessionLocal() as db:
        u = db.get(User, analyst.id)
        assert u is not None
        confirm_totp_enrollment(db, user=u, code=totp.at(t_now - 60), at_timestamp=t_now - 60)

    # 2. Enrolled analyst password login returns MFA challenge (NO access token / cookie yet)
    r2 = client.post(
        "/v1/auth/login",
        json={"identifier": "an.mfa@artha.local", "password": "AnalystMfa!123"},
    )
    assert r2.status_code == 200
    chal_body = r2.json()
    assert chal_body["mfa_required"] is True
    assert "totp" in chal_body["available_methods"]
    assert "access_token" not in chal_body
    chal_token = chal_body["mfa_challenge_token"]

    # MFA challenge token cannot be used as Bearer access token
    as_access = client.get("/v1/ops/metrics", headers={"Authorization": f"Bearer {chal_token}"})
    assert as_access.status_code == 401
    assert as_access.json()["error"]["code"] == "INVALID_TOKEN"

    # Complete MFA challenge with valid TOTP
    mfa_ok = client.post(
        "/v1/auth/mfa/verify",
        json={"mfa_challenge_token": chal_token, "totp_code": totp.at(t_now)},
    )
    assert mfa_ok.status_code == 200
    full_tok = mfa_ok.json()["access_token"]
    full_claims = decode_access_token(full_tok)
    assert full_claims["mfa_verified"] is True
    assert full_claims["amr"] == ["pwd", "totp"]
    assert "artha_refresh_token" in mfa_ok.cookies

    # Protected analyst API succeeds now
    ops = client.get("/v1/ops/metrics", headers={"Authorization": f"Bearer {full_tok}"})
    assert ops.status_code == 200

    # Replaying the same MFA challenge token is rejected
    replay = client.post(
        "/v1/auth/mfa/verify",
        json={"mfa_challenge_token": chal_token, "totp_code": totp.at(t_now)},
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "MFA_CHALLENGE_INVALID"

    # Expired MFA challenge token is rejected
    expired_chal, _, _ = create_mfa_challenge_token(
        user_id=analyst.id, role="analyst", amr=["pwd"], ttl_seconds=-5
    )
    exp_resp = client.post(
        "/v1/auth/mfa/verify",
        json={"mfa_challenge_token": expired_chal, "totp_code": "123456"},
    )
    assert exp_resp.status_code == 401
    assert exp_resp.json()["error"]["code"] == "MFA_CHALLENGE_INVALID"


def test_analyst_google_login_requires_mfa_when_enrolled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    analyst = _seed_user("an.google@artha.local", "AnalystGoog!123", "analyst")
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret, interval=30)
    t_now = int(time.time())
    with db_module.SessionLocal() as db:
        u = db.get(User, analyst.id)
        assert u is not None
        from app.models import UserTotpFactor
        from app.modules.artha_guard.totp_service import encrypt_totp_secret

        db.add(
            UserTotpFactor(
                user_id=u.id,
                encrypted_secret=encrypt_totp_secret(secret, user_id=u.id),
                is_enabled=True,
                last_used_step=(t_now - 60) // 30,
            )
        )
        db.commit()

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "artha-test-google.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "google-secret")
    monkeypatch.setenv("ARTHA_GOOGLE_REDIRECT_URIS", "http://localhost:3000/auth/google/callback")
    get_settings.cache_clear()

    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub = priv.public_key()
    now = datetime.now(UTC)

    start = client.get(
        "/v1/auth/google/start?redirect_uri=http://localhost:3000/auth/google/callback"
    )
    state = start.json()["state"]
    with db_module.SessionLocal() as db:
        nonce = db.get(OidcState, state).nonce  # type: ignore[union-attr]

    id_tok = jwt.encode(
        {
            "sub": "google-an-1",
            "iss": "https://accounts.google.com",
            "aud": "artha-test-google.apps.googleusercontent.com",
            "exp": int((now + timedelta(minutes=5)).timestamp()),
            "iat": int(now.timestamp()),
            "nonce": nonce,
            "email": "an.google@artha.local",
            "email_verified": True,
        },
        priv,
        algorithm="RS256",
    )
    monkeypatch.setattr(
        httpx, "post", lambda *a, **kw: httpx.Response(200, json={"id_token": id_tok})
    )

    class _FakeJwk:
        def __init__(self, key):
            self.key = key

    monkeypatch.setattr(
        jwt.PyJWKClient, "get_signing_key_from_jwt", lambda self, token: _FakeJwk(pub)
    )

    cb = client.post(
        "/v1/auth/google/callback",
        json={
            "code": "code-g",
            "state": state,
            "redirect_uri": "http://localhost:3000/auth/google/callback",
        },
    )
    assert cb.status_code == 200
    assert cb.json()["mfa_required"] is True

    fin = client.post(
        "/v1/auth/mfa/verify",
        json={"mfa_challenge_token": cb.json()["mfa_challenge_token"], "totp_code": totp.at(t_now)},
    )
    assert fin.status_code == 200
    claims = decode_access_token(fin.json()["access_token"])
    assert claims["mfa_verified"] is True
    assert claims["amr"] == ["google", "totp"]


def test_admin_passkey_satisfies_mfa_and_step_up_enforced(client: TestClient) -> None:
    admin = _seed_user("admin.pk@artha.local", "AdminPk!1234", "admin")
    analyst = _seed_user("an.target@artha.local", "TargetAn!1234", "analyst")

    # Admin logs in (unenrolled) -> restricted token allows passkey registration
    r1 = client.post(
        "/v1/auth/login",
        json={"identifier": "admin.pk@artha.local", "password": "AdminPk!1234"},
    )
    restricted_tok = r1.json()["access_token"]
    headers = {"Authorization": f"Bearer {restricted_tok}"}

    priv, cose_key = _make_p256_keypair()
    cred_id = secrets.token_bytes(32)
    opt = client.post("/v1/auth/passkeys/register/options", headers=headers).json()
    reg_cred = _build_registration_credential(
        priv_key=priv, cose_key=cose_key, cred_id=cred_id, challenge_b64=opt["options"]["challenge"]
    )
    assert (
        client.post(
            "/v1/auth/passkeys/register/verify",
            headers=headers,
            json={"challenge_id": opt["challenge_id"], "credential": reg_cred},
        ).status_code
        == 200
    )

    # Passkey login satisfies MFA directly without redundant TOTP prompt
    aopt = client.post(
        "/v1/auth/passkeys/authenticate/options", json={"identifier": "admin.pk@artha.local"}
    ).json()
    assertion = _build_assertion_credential(
        priv_key=priv, cred_id=cred_id, challenge_b64=aopt["options"]["challenge"]
    )
    pk_login = client.post(
        "/v1/auth/mobile/passkeys/authenticate/verify",
        json={"challenge_id": aopt["challenge_id"], "credential": assertion},
    )
    assert pk_login.status_code == 200
    full_tok = pk_login.json()["access_token"]
    claims = decode_access_token(full_tok)
    assert claims["mfa_verified"] is True
    assert claims["amr"] == ["passkey", "uv"]

    # Stale auth_time (> 15 min) rejected on sensitive admin-reset (step-up)
    stale_tok, _ = create_access_token(
        user_id=admin.id,
        role="admin",
        amr=["passkey", "uv"],
        mfa_verified=True,
        auth_time=int(time.time()) - 3600,
    )
    stale_resp = client.post(
        "/v1/auth/recovery/admin-reset",
        headers={"Authorization": f"Bearer {stale_tok}"},
        json={"target_user_id": str(analyst.id)},
    )
    assert stale_resp.status_code == 403
    assert stale_resp.json()["error"]["code"] == "FRESH_AUTH_REQUIRED"

    # Fresh passkey session succeeds on admin-reset
    fresh_resp = client.post(
        "/v1/auth/recovery/admin-reset",
        headers={"Authorization": f"Bearer {full_tok}"},
        json={"target_user_id": str(analyst.id), "reason": "Confirmed hardware loss"},
    )
    assert fresh_resp.status_code == 200
    assert fresh_resp.json()["status"] == "mfa_reset"
    assert claims["mfa_level"] == "strong"


def test_mfa_challenge_concurrency_type_mismatch_and_step_up_routes(
    client: TestClient,
) -> None:
    analyst = _seed_user("conc.mfa@artha.local", "ConcMfa!1234", "analyst")
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret, interval=30)
    t_now = int(time.time())
    with db_module.SessionLocal() as db:
        u = db.get(User, analyst.id)
        assert u is not None
        from app.models import UserTotpFactor
        from app.modules.artha_guard.totp_service import encrypt_totp_secret

        db.add(
            UserTotpFactor(
                user_id=u.id,
                encrypted_secret=encrypt_totp_secret(secret, user_id=u.id),
                is_enabled=True,
                last_used_step=(t_now - 60) // 30,
            )
        )
        db.commit()

    # Wrong token type (normal access token) rejected at /mfa/verify
    access_tok, _ = create_access_token(
        user_id=analyst.id, role="analyst", amr=["pwd"], mfa_verified=False
    )
    bad_type = client.post(
        "/v1/auth/mfa/verify",
        json={"mfa_challenge_token": access_tok, "totp_code": totp.at(t_now)},
    )
    assert bad_type.status_code == 401
    assert bad_type.json()["error"]["code"] == "MFA_CHALLENGE_INVALID"

    # Concurrent MFA challenge completion: only 1 of 4 threads succeeds
    login_res = client.post(
        "/v1/auth/login",
        json={"identifier": "conc.mfa@artha.local", "password": "ConcMfa!1234"},
    ).json()
    chal_tok = login_res["mfa_challenge_token"]
    code_now = totp.at(t_now)

    def _attempt() -> str:
        with db_module.SessionLocal() as db:
            try:
                complete_mfa_challenge(
                    db,
                    mfa_challenge_token=chal_tok,
                    totp_code=code_now,
                    client_ip="127.0.0.1",
                )
                return "ok"
            except ArthaError as exc:
                return exc.code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: _attempt(), range(4)))
    assert results.count("ok") == 1
    assert results.count("MFA_CHALLENGE_INVALID") == 3

    # Stale token rejected on passkey removal, TOTP disable/reset, and recovery-code regeneration
    stale_tok, _ = create_access_token(
        user_id=analyst.id,
        role="analyst",
        amr=["pwd", "totp"],
        mfa_verified=True,
        auth_time=int(time.time()) - 3600,
    )
    stale_hdr = {"Authorization": f"Bearer {stale_tok}"}
    assert client.delete(f"/v1/auth/passkeys/{uuid.uuid4()}", headers=stale_hdr).status_code == 403
    assert (
        client.post(
            "/v1/auth/totp/disable", headers=stale_hdr, json={"current_password": "ConcMfa!1234"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/v1/auth/totp/reset", headers=stale_hdr, json={"current_password": "ConcMfa!1234"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/v1/auth/recovery/codes/regenerate",
            headers=stale_hdr,
            json={"current_password": "ConcMfa!1234"},
        ).status_code
        == 403
    )



def test_refresh_preserves_recovery_assurance_and_auth_time(client) -> None:
    """Refreshing a recovery session must preserve mfa_level='recovery', amr, and auth_time."""
    from app.modules.artha_guard.recovery_service import generate_recovery_codes
    from app.modules.artha_guard.totp_service import confirm_totp_enrollment, start_totp_enrollment

    analyst = _seed_user("rec.refresh@artha.local", "RecRefresh!123", "analyst")
    with db_module.SessionLocal() as db:
        u = db.get(User, analyst.id)
        assert u is not None
        started = start_totp_enrollment(db, user=u)
        confirm_totp_enrollment(db, user=u, code=pyotp.TOTP(started["manual_entry_key"]).now())
        codes = generate_recovery_codes(db, user=u)["codes"]

    # Login -> MFA challenge -> complete with recovery code
    login_resp = client.post(
        "/v1/auth/mobile/login",
        json={"identifier": "rec.refresh@artha.local", "password": "RecRefresh!123"},
    )
    assert login_resp.status_code == 200
    chal_tok = login_resp.json()["mfa_challenge_token"]

    rec_resp = client.post(
        "/v1/auth/mobile/mfa/verify",
        json={"mfa_challenge_token": chal_tok, "recovery_code": codes[0]},
    )
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()
    rec_claims = decode_access_token(rec_data["access_token"])
    assert rec_claims["mfa_verified"] is True
    assert rec_claims["mfa_level"] == "recovery"
    assert "recovery_code" in rec_claims["amr"]
    original_auth_time = rec_claims["auth_time"]

    # Refreshing must NOT upgrade mfa_level to 'strong' or reset auth_time
    ref_resp = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": rec_data["refresh_token"]},
    )
    assert ref_resp.status_code == 200
    ref_claims = decode_access_token(ref_resp.json()["access_token"])
    assert ref_claims["mfa_verified"] is True
    assert ref_claims["mfa_level"] == "recovery"
    assert ref_claims["amr"] == rec_claims["amr"]
    assert ref_claims["auth_time"] == original_auth_time


def test_privileged_passkey_loss_recovery_enforces_reenrollment_and_no_otp_elevation(
    client,
) -> None:
    """Privileged recovery leaving zero MFA factors must require enrollment; OTP refresh must not elevate."""
    from app.models import UserPasskey
    from app.modules.artha_guard.recovery_service import generate_recovery_codes
    from app.modules.artha_guard.service import _issue_session_tokens
    from app.modules.artha_guard.totp_service import confirm_totp_enrollment, start_totp_enrollment

    analyst = _seed_user("pk.loss@artha.local", "PkLoss!1234", "analyst")
    with db_module.SessionLocal() as db:
        u = db.get(User, analyst.id)
        assert u is not None
        db.add(
            UserPasskey(
                user_id=u.id,
                credential_id="lost-cred-1",
                public_key_b64="cHVibGlj",
                sign_count=0,
                transports=["internal"],
                device_name="Lost Phone",
            )
        )
        db.commit()
        codes = generate_recovery_codes(db, user=u)["codes"]

    # Recover and revoke the only passkey -> no remaining MFA factors
    rec_resp = client.post(
        "/v1/auth/mobile/recovery/verify-code",
        json={
            "identifier": "pk.loss@artha.local",
            "password": "PkLoss!1234",
            "recovery_code": codes[0],
            "revoke_lost_passkeys": True,
        },
    )
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()
    claims = decode_access_token(rec_data["access_token"])
    assert claims["mfa_enrollment_required"] is True
    assert claims["mfa_verified"] is False
    assert claims["mfa_level"] == "none"

    blocked = client.get(
        "/v1/ops/metrics",
        headers={"Authorization": f"Bearer {rec_data['access_token']}"},
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "MFA_ENROLLMENT_REQUIRED"

    # Refreshing before enrolling keeps enrollment gate active
    ref1 = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": rec_data["refresh_token"]},
    )
    assert ref1.status_code == 200
    ref1_claims = decode_access_token(ref1.json()["access_token"])
    assert ref1_claims["mfa_enrollment_required"] is True
    assert ref1_claims["mfa_verified"] is False
    assert ref1_claims["mfa_level"] == "none"

    # Enrolling TOTP with real 6-digit proof unlocks strong MFA on next refresh
    with db_module.SessionLocal() as db:
        u = db.get(User, analyst.id)
        assert u is not None
        started = start_totp_enrollment(db, user=u)
        confirm_totp_enrollment(db, user=u, code=pyotp.TOTP(started["manual_entry_key"]).now())

    ref2 = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": ref1.json()["refresh_token"]},
    )
    assert ref2.status_code == 200
    ref2_claims = decode_access_token(ref2.json()["access_token"])
    assert ref2_claims["mfa_enrollment_required"] is False
    assert ref2_claims["mfa_verified"] is True
    assert ref2_claims["mfa_level"] == "strong"

    ok_ops = client.get(
        "/v1/ops/metrics",
        headers={"Authorization": f"Bearer {ref2.json()['access_token']}"},
    )
    assert ok_ops.status_code == 200

    # Customer with TOTP enrolled who logs in without MFA (e.g., OTP) must NOT elevate on refresh
    cust = _seed_user("cust.otp.ref@artha.local", "CustOtp!123", "customer")
    with db_module.SessionLocal() as db:
        cu = db.get(User, cust.id)
        assert cu is not None
        started = start_totp_enrollment(db, user=cu)
        confirm_totp_enrollment(db, user=cu, code=pyotp.TOTP(started["manual_entry_key"]).now())
        otp_tokens, _ = _issue_session_tokens(
            db, user=cu, amr=["email_otp"], mfa_verified=False, mfa_enrollment_required=False
        )
        db.commit()

    cust_ref = client.post(
        "/v1/auth/mobile/refresh",
        json={"refresh_token": otp_tokens.refresh_token},
    )
    assert cust_ref.status_code == 200
    cust_claims = decode_access_token(cust_ref.json()["access_token"])
    assert cust_claims["mfa_verified"] is False
    assert cust_claims["mfa_level"] == "none"
    assert cust_claims["amr"] == ["email_otp"]


def test_mobile_google_oidc_custom_scheme_and_binding_enforcement(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mobile Google OIDC uses in.artha.mobile://auth/google/callback and rejects 10.0.2.2:3000."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "artha-test-google.apps.googleusercontent.com")
    get_settings.cache_clear()

    # Old emulator URL must remain rejected
    bad = client.get(
        "/v1/auth/mobile/google/start",
        params={"redirect_uri": "http://10.0.2.2:3000/auth/google/callback"},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "INVALID_REDIRECT_URI"

    # Dedicated Android custom-scheme redirect URI succeeds and returns PKCE URL + binding_secret
    ok = client.get(
        "/v1/auth/mobile/google/start",
        params={"redirect_uri": "in.artha.mobile://auth/google/callback"},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert "code_challenge_method=S256" in data["authorization_url"]
    assert "in.artha.mobile%3A%2F%2Fauth%2Fgoogle%2Fcallback" in data["authorization_url"]
    assert len(data["binding_secret"]) >= 16

    # Web Google OIDC endpoint remains intact
    web_ok = client.get(
        "/v1/auth/google/start",
        params={"redirect_uri": "http://localhost:3000/auth/google/callback"},
    )
    assert web_ok.status_code == 200
    assert "artha_oidc_bind" in web_ok.cookies
