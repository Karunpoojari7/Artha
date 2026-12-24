"""Tests for one-time recovery codes, passkey-loss recovery, TOTP reset, and privileged guards."""

from __future__ import annotations

import secrets
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pyotp
import pytest
from fastapi.testclient import TestClient

from app.core import database as db_module
from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import RefreshToken, User, UserPasskey, UserRecoveryCode
from app.modules.artha_guard.recovery_service import consume_recovery_code
from app.modules.artha_guard.security import hash_password
from app.modules.artha_guard.totp_service import confirm_totp_enrollment


@pytest.fixture(autouse=True)
def _reset_recovery() -> None:
    auth_rate_limiter.reset()
    get_settings.cache_clear()


def _register_and_login(client: TestClient, email: str, password: str) -> tuple[str, str]:
    reg = client.post("/v1/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201
    login = client.post("/v1/auth/mobile/login", json={"identifier": email, "password": password})
    assert login.status_code == 200
    body = login.json()
    return str(body["access_token"]), str(body["refresh_token"])


def test_recovery_code_generation_hashing_regeneration_and_totp_reset(
    client: TestClient,
) -> None:
    token, refresh_tok = _register_and_login(client, "rec.user@artha.local", "RecPass!1234")
    headers = {"Authorization": f"Bearer {token}"}

    # Generate 10 codes
    gen = client.post("/v1/auth/recovery/codes/generate", headers=headers)
    assert gen.status_code == 200
    codes = gen.json()["codes"]
    assert len(codes) == 10
    assert len(set(codes)) == 10

    # Plaintext codes never stored in DB
    with db_module.SessionLocal() as db:
        rows = db.query(UserRecoveryCode).all()
        assert len(rows) == 10
        for r in rows:
            for c in codes:
                assert c not in r.code_hash
                assert c.replace("-", "") not in r.code_hash

    st = client.get("/v1/auth/recovery/codes/status", headers=headers)
    assert st.status_code == 200
    assert st.json()["remaining_count"] == 10

    # Regeneration requires reauthentication and invalidates previous codes
    no_reauth = client.post("/v1/auth/recovery/codes/regenerate", headers=headers, json={})
    assert no_reauth.status_code == 401

    regen = client.post(
        "/v1/auth/recovery/codes/regenerate",
        headers=headers,
        json={"current_password": "RecPass!1234"},
    )
    assert regen.status_code == 200
    new_codes = regen.json()["codes"]
    assert len(new_codes) == 10
    assert set(new_codes).isdisjoint(set(codes))

    # Old code rejected
    old_use = client.post(
        "/v1/auth/recovery/verify-code",
        json={
            "identifier": "rec.user@artha.local",
            "password": "RecPass!1234",
            "recovery_code": codes[0],
        },
    )
    assert old_use.status_code == 401
    assert old_use.json()["error"]["code"] == "INVALID_RECOVERY_CODE"

    # Enroll TOTP and then reset TOTP -> must revoke active refresh tokens AND recovery codes
    enroll = client.post("/v1/auth/totp/enroll/start", headers=headers).json()
    totp = pyotp.TOTP(enroll["manual_entry_key"], interval=30)
    t_now = int(time.time())
    with db_module.SessionLocal() as db:
        u = db.query(User).filter(User.email == "rec.user@artha.local").one()
        confirm_totp_enrollment(db, user=u, code=totp.at(t_now - 60), at_timestamp=t_now - 60)

    reset_resp = client.post(
        "/v1/auth/totp/reset", headers=headers, json={"current_password": "RecPass!1234"}
    )
    assert reset_resp.status_code == 200

    # Prior refresh token revoked by TOTP reset
    ref_resp = client.post("/v1/auth/mobile/refresh", json={"refresh_token": refresh_tok})
    assert ref_resp.status_code == 401

    # Prior recovery codes invalidated by TOTP reset
    st2 = client.get("/v1/auth/recovery/codes/status", headers=headers)
    assert st2.json()["remaining_count"] == 0


def test_recovery_code_concurrent_reuse_prevention(client: TestClient) -> None:
    token, _ = _register_and_login(client, "conc.rec@artha.local", "ConcRec!1234")
    headers = {"Authorization": f"Bearer {token}"}
    codes = client.post("/v1/auth/recovery/codes/generate", headers=headers).json()["codes"]
    target_code = codes[0]

    with db_module.SessionLocal() as db:
        user_id = db.query(User).filter(User.email == "conc.rec@artha.local").one().id

    def _attempt() -> str:
        with db_module.SessionLocal() as db:
            u = db.get(User, user_id)
            assert u is not None
            try:
                consume_recovery_code(db, user=u, raw_code=target_code)
                return "ok"
            except ArthaError as exc:
                return exc.code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: _attempt(), range(4)))

    assert results.count("ok") == 1
    assert results.count("INVALID_RECOVERY_CODE") == 3


def test_passkey_loss_recovery_revokes_sessions_and_sends_resend_email(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARTHA_EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_recovery_key")
    monkeypatch.setenv("EMAIL_FROM", "security@artha.example")
    get_settings.cache_clear()

    sent_emails: list[dict[str, object]] = []
    real_async_client = httpx.AsyncClient

    def _transport(request: httpx.Request) -> httpx.Response:
        import json

        sent_emails.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"id": "email_rec_1"})

    class _PatchedClient(real_async_client):  # type: ignore[misc, valid-type]
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(_transport)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _PatchedClient)

    token, old_refresh = _register_and_login(client, "lost.pk@artha.local", "LostPk!12345")
    headers = {"Authorization": f"Bearer {token}"}
    codes = client.post("/v1/auth/recovery/codes/generate", headers=headers).json()["codes"]

    # Seed a passkey for the user
    with db_module.SessionLocal() as db:
        u = db.query(User).filter(User.email == "lost.pk@artha.local").one()
        db.add(
            UserPasskey(
                user_id=u.id,
                credential_id=secrets.token_urlsafe(24),
                public_key_b64="dummy-pk",
                device_name="Lost Phone",
            )
        )
        db.commit()

    # Recover account with password + recovery code -> revokes lost passkey & old refresh token
    rec = client.post(
        "/v1/auth/recovery/verify-code",
        json={
            "identifier": "lost.pk@artha.local",
            "password": "LostPk!12345",
            "recovery_code": codes[0],
            "revoke_lost_passkeys": True,
        },
    )
    assert rec.status_code == 200
    assert "access_token" in rec.json()
    assert "artha_refresh_token" in rec.cookies

    # Old refresh token was revoked
    assert (
        client.post("/v1/auth/mobile/refresh", json={"refresh_token": old_refresh}).status_code
        == 401
    )

    # Passkey was revoked
    with db_module.SessionLocal() as db:
        u = db.query(User).filter(User.email == "lost.pk@artha.local").one()
        active_pk = (
            db.query(UserPasskey)
            .filter(UserPasskey.user_id == u.id, UserPasskey.revoked_at.is_(None))
            .count()
        )
        assert active_pk == 0

    # Single-use: reusing same recovery code fails
    reuse = client.post(
        "/v1/auth/recovery/verify-code",
        json={
            "identifier": "lost.pk@artha.local",
            "password": "LostPk!12345",
            "recovery_code": codes[0],
        },
    )
    assert reuse.status_code == 401

    # Resend security notifications were sent (generation + recovery)
    assert len(sent_emails) == 2
    assert "recovery" in str(sent_emails[-1]["text"]).lower()


def test_privileged_user_recovery_restrictions_and_admin_reset(
    client: TestClient,
) -> None:
    with db_module.SessionLocal() as db:
        analyst = User(
            email="analyst.rec@artha.local",
            password_hash=hash_password("AnalystPass!123"),
            role="analyst",
            status="active",
            email_verified=True,
        )
        admin = User(
            email="admin.rec@artha.local",
            password_hash=hash_password("AdminPass!1234"),
            role="admin",
            status="active",
            email_verified=True,
        )
        db.add_all([analyst, admin])
        db.commit()
        analyst_id = analyst.id
        admin_id = admin.id

    analyst_tok = client.post(
        "/v1/auth/mobile/login",
        json={"identifier": "analyst.rec@artha.local", "password": "AnalystPass!123"},
    ).json()["access_token"]
    admin_tok = client.post(
        "/v1/auth/mobile/login",
        json={"identifier": "admin.rec@artha.local", "password": "AdminPass!1234"},
    ).json()["access_token"]

    # Enroll TOTP & generate recovery codes for analyst
    a_headers = {"Authorization": f"Bearer {analyst_tok}"}
    secret = client.post("/v1/auth/totp/enroll/start", headers=a_headers).json()["manual_entry_key"]
    totp = pyotp.TOTP(secret, interval=30)
    with db_module.SessionLocal() as db:
        u = db.get(User, analyst_id)
        assert u is not None
        confirm_totp_enrollment(db, user=u, code=totp.now())
    codes = client.post("/v1/auth/recovery/codes/generate", headers=a_headers).json()["codes"]

    # Analyst cannot wipe both passkeys & TOTP via self-service recovery
    blocked = client.post(
        "/v1/auth/recovery/verify-code",
        json={
            "identifier": "analyst.rec@artha.local",
            "password": "AnalystPass!123",
            "recovery_code": codes[0],
            "revoke_lost_passkeys": True,
            "reset_totp": True,
        },
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "PRIVILEGED_MFA_RECOVERY_RESTRICTED"

    # Analyst cannot call admin-reset
    non_admin = client.post(
        "/v1/auth/recovery/admin-reset",
        headers=a_headers,
        json={"target_user_id": str(analyst_id)},
    )
    assert non_admin.status_code == 403

    # Admin cannot self-reset own MFA
    adm_headers = {"Authorization": f"Bearer {admin_tok}"}
    self_reset = client.post(
        "/v1/auth/recovery/admin-reset",
        headers=adm_headers,
        json={"target_user_id": str(admin_id)},
    )
    assert self_reset.status_code == 403
    assert self_reset.json()["error"]["code"] == "SELF_ADMIN_RESET_FORBIDDEN"

    # Admin resets analyst's MFA -> revokes sessions & disables TOTP
    ok_reset = client.post(
        "/v1/auth/recovery/admin-reset",
        headers=adm_headers,
        json={"target_user_id": str(analyst_id), "reason": "Lost hardware key"},
    )
    assert ok_reset.status_code == 200
    assert ok_reset.json()["status"] == "mfa_reset"

    with db_module.SessionLocal() as db:
        active_sessions = (
            db.query(RefreshToken)
            .filter(RefreshToken.user_id == analyst_id, RefreshToken.revoked_at.is_(None))
            .count()
        )
        assert active_sessions == 0
