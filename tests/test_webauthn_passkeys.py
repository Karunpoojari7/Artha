"""Cryptographic WebAuthn passkey registration, authentication, counter, and Redis tests."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import struct

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.core.rate_limit import auth_rate_limiter
from app.modules.artha_guard.webauthn_service import WebAuthnChallengeStore, challenge_store


@pytest.fixture(autouse=True)
def _reset_webauthn() -> None:
    auth_rate_limiter.reset()
    challenge_store.reset()
    get_settings.cache_clear()


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_p256_keypair():
    priv = ec.generate_private_key(ec.SECP256R1())
    pub = priv.public_key().public_numbers()
    x = pub.x.to_bytes(32, "big")
    y = pub.y.to_bytes(32, "big")
    cose_key = cbor2.dumps(
        {
            1: 2,  # kty: EC2
            3: -7,  # alg: ES256
            -1: 1,  # crv: P-256
            -2: x,
            -3: y,
        }
    )
    return priv, cose_key


def _build_registration_credential(
    *,
    priv_key: ec.EllipticCurvePrivateKey,
    cose_key: bytes,
    cred_id: bytes,
    challenge_b64: str,
    rp_id: str = "localhost",
    origin: str = "http://localhost:3000",
    flags: int = 0x45,  # UP (0x01) | UV (0x04) | AT (0x40)
    sign_count: int = 0,
) -> dict[str, object]:
    rp_hash = hashlib.sha256(rp_id.encode("utf-8")).digest()
    aaguid = b"\x00" * 16
    attested_cred_data = aaguid + struct.pack(">H", len(cred_id)) + cred_id + cose_key
    auth_data = rp_hash + bytes([flags]) + struct.pack(">I", sign_count) + attested_cred_data
    attestation_obj = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
    client_data = json.dumps(
        {
            "type": "webauthn.create",
            "challenge": challenge_b64,
            "origin": origin,
            "crossOrigin": False,
        }
    ).encode("utf-8")
    cred_b64 = bytes_to_base64url(cred_id)
    return {
        "id": cred_b64,
        "rawId": cred_b64,
        "type": "public-key",
        "response": {
            "clientDataJSON": _b64u(client_data),
            "attestationObject": _b64u(attestation_obj),
            "transports": ["internal"],
        },
    }


def _build_assertion_credential(
    *,
    priv_key: ec.EllipticCurvePrivateKey,
    cred_id: bytes,
    challenge_b64: str,
    rp_id: str = "localhost",
    origin: str = "http://localhost:3000",
    flags: int = 0x05,  # UP (0x01) | UV (0x04)
    sign_count: int = 0,
    corrupt_signature: bool = False,
) -> dict[str, object]:
    rp_hash = hashlib.sha256(rp_id.encode("utf-8")).digest()
    auth_data = rp_hash + bytes([flags]) + struct.pack(">I", sign_count)
    client_data = json.dumps(
        {
            "type": "webauthn.get",
            "challenge": challenge_b64,
            "origin": origin,
            "crossOrigin": False,
        }
    ).encode("utf-8")
    client_hash = hashlib.sha256(client_data).digest()
    signature = priv_key.sign(auth_data + client_hash, ec.ECDSA(hashes.SHA256()))
    if corrupt_signature:
        signature = bytes([signature[0] ^ 0xFF]) + signature[1:]
    cred_b64 = bytes_to_base64url(cred_id)
    return {
        "id": cred_b64,
        "rawId": cred_b64,
        "type": "public-key",
        "response": {
            "clientDataJSON": _b64u(client_data),
            "authenticatorData": _b64u(auth_data),
            "signature": _b64u(signature),
        },
    }


def _register_and_login(client: TestClient, email: str, password: str) -> str:
    reg = client.post("/v1/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201
    login = client.post("/v1/auth/login", json={"identifier": email, "password": password})
    assert login.status_code == 200
    return str(login.json()["access_token"])


def test_passkey_registration_auth_zero_counter_and_management(client: TestClient) -> None:
    token = _register_and_login(client, "passkey.user@artha.local", "PasskeyTest!123")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Start registration
    opt_resp = client.post("/v1/auth/passkeys/register/options", headers=headers)
    assert opt_resp.status_code == 200
    reg_body = opt_resp.json()
    challenge_id = reg_body["challenge_id"]
    challenge_b64 = reg_body["options"]["challenge"]

    priv, cose_key = _make_p256_keypair()
    cred_id = secrets.token_bytes(32)
    reg_cred = _build_registration_credential(
        priv_key=priv, cose_key=cose_key, cred_id=cred_id, challenge_b64=challenge_b64
    )

    # 2. Complete registration
    ver_resp = client.post(
        "/v1/auth/passkeys/register/verify",
        headers=headers,
        json={"challenge_id": challenge_id, "credential": reg_cred, "device_name": "Pixel 8"},
    )
    assert ver_resp.status_code == 200
    pk = ver_resp.json()
    assert pk["device_name"] == "Pixel 8"
    assert pk["sign_count"] == 0

    # Replayed registration challenge must fail
    replay_reg = client.post(
        "/v1/auth/passkeys/register/verify",
        headers=headers,
        json={"challenge_id": challenge_id, "credential": reg_cred},
    )
    assert replay_reg.status_code == 401
    assert replay_reg.json()["error"]["code"] == "WEBAUTHN_CHALLENGE_INVALID"

    # 3. Authenticate with zero-counter platform passkey (0 -> 0 must succeed)
    auth_opt = client.post(
        "/v1/auth/passkeys/authenticate/options",
        json={"identifier": "passkey.user@artha.local"},
    )
    assert auth_opt.status_code == 200
    auth_cid = auth_opt.json()["challenge_id"]
    auth_chal = auth_opt.json()["options"]["challenge"]

    assertion = _build_assertion_credential(
        priv_key=priv, cred_id=cred_id, challenge_b64=auth_chal, sign_count=0
    )
    auth_ver = client.post(
        "/v1/auth/passkeys/authenticate/verify",
        json={"challenge_id": auth_cid, "credential": assertion},
    )
    assert auth_ver.status_code == 200
    assert "access_token" in auth_ver.json()
    assert "refresh_token" not in auth_ver.json()
    assert "artha_refresh_token" in auth_ver.cookies

    # Replayed auth challenge must fail
    replay_auth = client.post(
        "/v1/auth/passkeys/authenticate/verify",
        json={"challenge_id": auth_cid, "credential": assertion},
    )
    assert replay_auth.status_code == 401

    # 4. List, rename, and revoke
    listed = client.get("/v1/auth/passkeys", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    renamed = client.patch(
        f"/v1/auth/passkeys/{pk['id']}",
        headers=headers,
        json={"device_name": "Karun Pixel"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["device_name"] == "Karun Pixel"

    # Cross-user cannot rename or revoke
    other_token = _register_and_login(client, "other.user@artha.local", "OtherUser!123")
    cross = client.delete(
        f"/v1/auth/passkeys/{pk['id']}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert cross.status_code == 404

    revoked = client.delete(f"/v1/auth/passkeys/{pk['id']}", headers=headers)
    assert revoked.status_code == 204

    # Revoked credential cannot authenticate
    auth_opt2 = client.post("/v1/auth/passkeys/authenticate/options", json={})
    assertion2 = _build_assertion_credential(
        priv_key=priv,
        cred_id=cred_id,
        challenge_b64=auth_opt2.json()["options"]["challenge"],
    )
    revoked_auth = client.post(
        "/v1/auth/passkeys/authenticate/verify",
        json={"challenge_id": auth_opt2.json()["challenge_id"], "credential": assertion2},
    )
    assert revoked_auth.status_code == 401
    assert revoked_auth.json()["error"]["code"] == "WEBAUTHN_CREDENTIAL_INVALID"


def test_passkey_security_failures_origin_rp_sig_uv_and_cloned_counter(client: TestClient) -> None:
    token = _register_and_login(client, "sec.user@artha.local", "SecPass!1234")
    headers = {"Authorization": f"Bearer {token}"}
    priv, cose_key = _make_p256_keypair()
    cred_id = secrets.token_bytes(32)

    # Wrong origin during registration -> rejected
    opt = client.post("/v1/auth/passkeys/register/options", headers=headers).json()
    bad_origin_reg = _build_registration_credential(
        priv_key=priv,
        cose_key=cose_key,
        cred_id=cred_id,
        challenge_b64=opt["options"]["challenge"],
        origin="https://evil.example",
    )
    assert (
        client.post(
            "/v1/auth/passkeys/register/verify",
            headers=headers,
            json={"challenge_id": opt["challenge_id"], "credential": bad_origin_reg},
        ).status_code
        == 400
    )

    # Wrong RP ID during registration -> rejected
    opt2 = client.post("/v1/auth/passkeys/register/options", headers=headers).json()
    bad_rp_reg = _build_registration_credential(
        priv_key=priv,
        cose_key=cose_key,
        cred_id=cred_id,
        challenge_b64=opt2["options"]["challenge"],
        rp_id="evil.example",
    )
    assert (
        client.post(
            "/v1/auth/passkeys/register/verify",
            headers=headers,
            json={"challenge_id": opt2["challenge_id"], "credential": bad_rp_reg},
        ).status_code
        == 400
    )

    # Valid registration with sign_count=10
    opt3 = client.post("/v1/auth/passkeys/register/options", headers=headers).json()
    good_reg = _build_registration_credential(
        priv_key=priv,
        cose_key=cose_key,
        cred_id=cred_id,
        challenge_b64=opt3["options"]["challenge"],
        sign_count=10,
    )
    assert (
        client.post(
            "/v1/auth/passkeys/register/verify",
            headers=headers,
            json={"challenge_id": opt3["challenge_id"], "credential": good_reg},
        ).status_code
        == 200
    )

    # Invalid signature -> 401
    aopt1 = client.post("/v1/auth/passkeys/authenticate/options", json={}).json()
    bad_sig = _build_assertion_credential(
        priv_key=priv,
        cred_id=cred_id,
        challenge_b64=aopt1["options"]["challenge"],
        sign_count=11,
        corrupt_signature=True,
    )
    sig_resp = client.post(
        "/v1/auth/passkeys/authenticate/verify",
        json={"challenge_id": aopt1["challenge_id"], "credential": bad_sig},
    )
    assert sig_resp.status_code == 401

    # Missing UV (flags=0x01) -> 401
    aopt2 = client.post("/v1/auth/passkeys/authenticate/options", json={}).json()
    no_uv = _build_assertion_credential(
        priv_key=priv,
        cred_id=cred_id,
        challenge_b64=aopt2["options"]["challenge"],
        flags=0x01,
        sign_count=11,
    )
    assert (
        client.post(
            "/v1/auth/passkeys/authenticate/verify",
            json={"challenge_id": aopt2["challenge_id"], "credential": no_uv},
        ).status_code
        == 401
    )

    # Counter regression (stored 10, new 5) -> 401 WEBAUTHN_CLONED_CREDENTIAL
    aopt3 = client.post("/v1/auth/passkeys/authenticate/options", json={}).json()
    cloned = _build_assertion_credential(
        priv_key=priv,
        cred_id=cred_id,
        challenge_b64=aopt3["options"]["challenge"],
        sign_count=5,
    )
    cloned_resp = client.post(
        "/v1/auth/passkeys/authenticate/verify",
        json={"challenge_id": aopt3["challenge_id"], "credential": cloned},
    )
    assert cloned_resp.status_code == 401
    assert cloned_resp.json()["error"]["code"] == "WEBAUTHN_CLONED_CREDENTIAL"

    # Mobile endpoint returns TokenResponse with incremented counter (12 > 10)
    aopt4 = client.post("/v1/auth/passkeys/authenticate/options", json={}).json()
    mobile_assert = _build_assertion_credential(
        priv_key=priv,
        cred_id=cred_id,
        challenge_b64=aopt4["options"]["challenge"],
        sign_count=12,
    )
    mob_resp = client.post(
        "/v1/auth/mobile/passkeys/authenticate/verify",
        json={"challenge_id": aopt4["challenge_id"], "credential": mobile_assert},
    )
    assert mob_resp.status_code == 200
    assert "access_token" in mob_resp.json()
    assert "refresh_token" in mob_resp.json()


def test_production_challenge_store_fails_closed_without_redis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ARTHA_ENV", "production")
    monkeypatch.delenv("ARTHA_REDIS_URL", raising=False)
    store = WebAuthnChallengeStore()
    with pytest.raises(ArthaError) as exc:
        store.store("cid-1", {"flow": "authenticate"}, 300)
    assert exc.value.status_code == 503
    assert exc.value.code == "CHALLENGE_STORE_UNAVAILABLE"

    with pytest.raises(ArthaError) as exc2:
        store.consume("cid-1")
    assert exc2.value.status_code == 503
    assert exc2.value.code == "CHALLENGE_STORE_UNAVAILABLE"


def test_live_redis_challenge_store_single_use() -> None:
    redis_url = os.getenv("ARTHA_LIVE_REDIS_URL", "redis://127.0.0.1:6379/0")
    import redis  # type: ignore[import-untyped]

    r = redis.Redis.from_url(redis_url, socket_connect_timeout=1.0)
    try:
        r.ping()
    except (OSError, redis.exceptions.RedisError):
        pytest.skip("Live Redis not reachable on localhost:6379")

    old_env = os.environ.get("ARTHA_ENV")
    old_url = os.environ.get("ARTHA_REDIS_URL")
    try:
        os.environ["ARTHA_ENV"] = "production"
        os.environ["ARTHA_REDIS_URL"] = redis_url
        store = WebAuthnChallengeStore()
        cid = f"live-{secrets.token_hex(8)}"
        store.store(cid, {"challenge_b64": base64url_to_bytes("AQID").hex()}, 60)
        first = store.consume(cid)
        assert first is not None
        second = store.consume(cid)
        assert second is None
    finally:
        if old_env is None:
            os.environ.pop("ARTHA_ENV", None)
        else:
            os.environ["ARTHA_ENV"] = old_env
        if old_url is None:
            os.environ.pop("ARTHA_REDIS_URL", None)
        else:
            os.environ["ARTHA_REDIS_URL"] = old_url


def test_android_assetlinks_and_apk_key_hash_origin(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty_resp = client.get("/.well-known/assetlinks.json")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == []

    monkeypatch.setenv("ARTHA_ANDROID_PACKAGE_NAME", "in.artha.mobile.artha_mobile")
    monkeypatch.setenv(
        "ARTHA_ANDROID_SHA256_FINGERPRINTS",
        "A4:F3:B9:99:BF:C1:AF:CE:6F:9C:6D:D6:15:E6:E7:0C:53:C1:B7:90:36:F2:06:D2:52:F0:FB:40:60:B1:C8:D5",
    )
    get_settings.cache_clear()
    try:
        configured = client.get("/.well-known/assetlinks.json")
        assert configured.status_code == 200
        body = configured.json()
        assert len(body) == 1
        assert "delegate_permission/common.get_login_creds" in body[0]["relation"]
        assert body[0]["target"]["namespace"] == "android_app"
        assert body[0]["target"]["package_name"] == "in.artha.mobile.artha_mobile"
        assert body[0]["target"]["sha256_cert_fingerprints"] == [
            "A4:F3:B9:99:BF:C1:AF:CE:6F:9C:6D:D6:15:E6:E7:0C:53:C1:B7:90:36:F2:06:D2:52:F0:FB:40:60:B1:C8:D5"
        ]
    finally:
        get_settings.cache_clear()


def test_validate_webauthn_rp_id_rejects_scheme_path_port_and_ip() -> None:
    from app.core.errors import ArthaError
    from app.modules.artha_guard.webauthn_service import validate_webauthn_rp_id

    assert validate_webauthn_rp_id("auth.artha.in") == "auth.artha.in"
    assert validate_webauthn_rp_id("localhost") == "localhost"

    for invalid in (
        "",
        "https://auth.artha.in",
        "auth.artha.in/v1",
        "auth.artha.in:8001",
        "127.0.0.1",
        "10.0.2.2",
    ):
        with pytest.raises(ArthaError) as exc:
            validate_webauthn_rp_id(invalid)
        assert exc.value.code == "WEBAUTHN_RP_ID_INVALID"
