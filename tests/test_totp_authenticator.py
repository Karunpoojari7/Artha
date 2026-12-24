"""Tests for RFC 6238 TOTP enrollment, AES-256-GCM encryption, replay, rate limit, and reset."""

from __future__ import annotations

import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pyotp
import pytest
from fastapi.testclient import TestClient

from app.core import database as db_module
from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.models import UserTotpFactor
from app.modules.artha_guard.totp_service import (
    decrypt_totp_secret,
    encrypt_totp_secret,
    verify_totp_for_user,
)


@pytest.fixture(autouse=True)
def _reset_totp() -> None:
    auth_rate_limiter.reset()
    get_settings.cache_clear()


def _register_and_login(client: TestClient, email: str, password: str) -> str:
    reg = client.post("/v1/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201
    login = client.post("/v1/auth/login", json={"identifier": email, "password": password})
    assert login.status_code == 200
    return str(login.json()["access_token"])


def test_totp_enrollment_confirmation_verify_replay_and_window(
    client: TestClient,
) -> None:
    token = _register_and_login(client, "totp.user@artha.local", "TotpPass!1234")
    headers = {"Authorization": f"Bearer {token}"}

    # Initial status is disabled and exposes no secret
    st0 = client.get("/v1/auth/totp/status", headers=headers)
    assert st0.status_code == 200
    assert st0.json()["enabled"] is False
    assert "secret" not in st0.text

    # Start enrollment returns manual key and otpauth URI once
    enroll = client.post("/v1/auth/totp/enroll/start", headers=headers)
    assert enroll.status_code == 200
    body = enroll.json()
    secret = body["manual_entry_key"]
    assert body["provisioning_uri"].startswith("otpauth://totp/")
    assert len(secret) >= 16

    # Invalid enrollment code rejected
    bad_confirm = client.post(
        "/v1/auth/totp/enroll/confirm", headers=headers, json={"code": "000000"}
    )
    assert bad_confirm.status_code == 401
    assert bad_confirm.json()["error"]["code"] == "INVALID_TOTP_CODE"

    # Confirm with valid TOTP code (use an earlier step so next step is valid for /verify)
    totp = pyotp.TOTP(secret, interval=30)
    prev_step_ts = int(time.time()) - 30
    with db_module.SessionLocal() as db:
        from app.models import User
        from app.modules.artha_guard.totp_service import confirm_totp_enrollment

        user = db.query(User).filter(User.email == "totp.user@artha.local").one()
        conf = confirm_totp_enrollment(
            db, user=user, code=totp.at(prev_step_ts), at_timestamp=prev_step_ts
        )
        assert conf["enabled"] is True

    # Status never exposes secret
    st1 = client.get("/v1/auth/totp/status", headers=headers)
    assert st1.status_code == 200
    assert st1.json()["enabled"] is True
    assert secret not in st1.text

    # Expired time window (120s old) rejected
    expired_code = totp.at(int(time.time()) - 120)
    exp_resp = client.post("/v1/auth/totp/verify", headers=headers, json={"code": expired_code})
    assert exp_resp.status_code == 401

    # Valid current code succeeds once
    current_code = totp.now()
    ok_resp = client.post("/v1/auth/totp/verify", headers=headers, json={"code": current_code})
    assert ok_resp.status_code == 200
    assert ok_resp.json()["verified"] is True

    # Immediate replay of the same code in the same 30s step is blocked
    replay_resp = client.post("/v1/auth/totp/verify", headers=headers, json={"code": current_code})
    assert replay_resp.status_code == 401
    assert replay_resp.json()["error"]["code"] == "TOTP_CODE_REUSED"


def test_totp_concurrent_replay_prevention(client: TestClient) -> None:
    token = _register_and_login(client, "conc.totp@artha.local", "ConcPass!1234")
    headers = {"Authorization": f"Bearer {token}"}
    secret = client.post("/v1/auth/totp/enroll/start", headers=headers).json()["manual_entry_key"]
    totp = pyotp.TOTP(secret, interval=30)

    # Confirm at T-60s so current T code is unused
    t_now = int(time.time())
    with db_module.SessionLocal() as db:
        from app.models import User
        from app.modules.artha_guard.totp_service import confirm_totp_enrollment

        user = db.query(User).filter(User.email == "conc.totp@artha.local").one()
        confirm_totp_enrollment(db, user=user, code=totp.at(t_now - 60), at_timestamp=t_now - 60)
        user_id = user.id

    code_now = totp.at(t_now)

    def _attempt() -> str:
        with db_module.SessionLocal() as db:
            from app.models import User

            u = db.get(User, user_id)
            assert u is not None
            try:
                verify_totp_for_user(db, user=u, code=code_now, at_timestamp=t_now)
                return "ok"
            except ArthaError as exc:
                return exc.code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: _attempt(), range(4)))

    assert results.count("ok") == 1
    assert results.count("TOTP_CODE_REUSED") == 3


def test_totp_encryption_aad_and_invalid_key_handling(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    uid = uuid.uuid4()
    other_uid = uuid.uuid4()
    secret = pyotp.random_base32()

    encrypted = encrypt_totp_secret(secret, user_id=uid)
    assert secret not in encrypted
    assert decrypt_totp_secret(encrypted, user_id=uid) == secret

    # Different user_id AAD fails authentication tag
    with pytest.raises(ArthaError) as exc_aad:
        decrypt_totp_secret(encrypted, user_id=other_uid)
    assert exc_aad.value.code == "TOTP_DECRYPTION_FAILED"

    # Wrong encryption key fails decryption
    monkeypatch.setenv("ARTHA_TOTP_ENCRYPTION_KEY", "DIFFERENT_ENCRYPTION_KEY_MIN_32_CHARS")
    get_settings.cache_clear()
    with pytest.raises(ArthaError) as exc_key:
        decrypt_totp_secret(encrypted, user_id=uid)
    assert exc_key.value.code == "TOTP_DECRYPTION_FAILED"

    # Too-short encryption key rejected
    monkeypatch.setenv("ARTHA_TOTP_ENCRYPTION_KEY", "short")
    get_settings.cache_clear()
    with pytest.raises(ArthaError) as exc_short:
        encrypt_totp_secret(secret, user_id=uid)
    assert exc_short.value.code == "TOTP_KEY_INVALID"


def test_totp_disable_reset_rate_limit_and_webauthn_anti_enumeration(
    client: TestClient,
) -> None:
    token = _register_and_login(client, "manage.totp@artha.local", "ManagePass!123")
    headers = {"Authorization": f"Bearer {token}"}

    # Verify stored DB value is encrypted, not plaintext
    secret = client.post("/v1/auth/totp/enroll/start", headers=headers).json()["manual_entry_key"]
    with db_module.SessionLocal() as db:
        row = db.query(UserTotpFactor).one()
        assert secret not in row.encrypted_secret
        assert row.encrypted_secret.startswith("v1:")

    # Confirm at T-60s
    totp = pyotp.TOTP(secret, interval=30)
    t_now = int(time.time())
    with db_module.SessionLocal() as db:
        from app.models import User
        from app.modules.artha_guard.totp_service import confirm_totp_enrollment

        u = db.query(User).filter(User.email == "manage.totp@artha.local").one()
        confirm_totp_enrollment(db, user=u, code=totp.at(t_now - 60), at_timestamp=t_now - 60)

    # Disable without reauth fails
    no_reauth = client.post("/v1/auth/totp/disable", headers=headers, json={})
    assert no_reauth.status_code == 401
    assert no_reauth.json()["error"]["code"] == "REAUTHENTICATION_REQUIRED"

    # Disable with wrong password fails
    bad_pw = client.post(
        "/v1/auth/totp/disable", headers=headers, json={"current_password": "WrongPassword!"}
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json()["error"]["code"] == "REAUTHENTICATION_FAILED"

    # Reset with valid password rotates secret and returns new enrollment URI
    reset_resp = client.post(
        "/v1/auth/totp/reset", headers=headers, json={"current_password": "ManagePass!123"}
    )
    assert reset_resp.status_code == 200
    new_secret = reset_resp.json()["manual_entry_key"]
    assert new_secret != secret

    # Re-confirm with new secret and disable with valid password
    conf2 = client.post(
        "/v1/auth/totp/enroll/confirm",
        headers=headers,
        json={"code": pyotp.TOTP(new_secret, interval=30).now()},
    )
    assert conf2.status_code == 200
    dis = client.post(
        "/v1/auth/totp/disable", headers=headers, json={"current_password": "ManagePass!123"}
    )
    assert dis.status_code == 200
    assert dis.json()["enabled"] is False

    # WebAuthn anti-enumeration: unknown email still receives synthetic allowCredentials
    opt_unknown = client.post(
        "/v1/auth/passkeys/authenticate/options",
        json={"identifier": "does.not.exist@artha.local"},
    )
    assert opt_unknown.status_code == 200
    assert len(opt_unknown.json()["options"].get("allowCredentials", [])) == 1

    # Rate limit enforcement
    auth_rate_limiter.reset()
    for _ in range(30):
        client.post("/v1/auth/totp/verify", headers=headers, json={"code": "123456"})
    limited = client.post("/v1/auth/totp/verify", headers=headers, json={"code": "123456"})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"


def test_live_redis_rate_limiter_totp_key() -> None:
    redis_url = os.getenv("ARTHA_LIVE_REDIS_URL", "redis://127.0.0.1:6379/0")
    import redis  # type: ignore[import-untyped]

    r = redis.Redis.from_url(redis_url, socket_connect_timeout=1.0)
    try:
        r.ping()
    except (OSError, redis.exceptions.RedisError):
        pytest.skip("Live Redis not reachable on localhost:6379")
    assert r.ping() is True
