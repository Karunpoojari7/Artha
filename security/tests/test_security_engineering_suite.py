"""Comprehensive automated security test suite for ARTHA Security Engineering Centre."""

from __future__ import annotations

import base64
import os
import uuid
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core import database as db_module
from app.core.errors import ArthaError
from app.core.logging import redact_sensitive_text
from app.core.rate_limit import SlidingWindowRateLimiter, auth_rate_limiter
from app.models import User
from app.modules.artha_intel.crypto import (
    all_candidate_fingerprints,
    compute_keyed_fingerprint,
    decrypt_sensitive_indicator_value,
    encrypt_sensitive_indicator_value,
    get_intel_keyring,
)
from app.modules.artha_intel.provider import validate_outbound_endpoint
from app.modules.artha_response.evidence_crypto import (
    load_evidence_keyring,
    open_evidence_envelope,
    seal_evidence_envelope,
)
from app.modules.artha_response.evidence_store import (
    MAX_EVIDENCE_BYTES,
    sanitize_download_filename,
    validate_and_store_evidence_file,
)


def _register_and_login(
    client: TestClient, email: str, password: str = "StrongPass#2026"
) -> tuple[str, str]:
    reg = client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Sec Test User"},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/v1/auth/mobile/login", json={"identifier": email, "password": password})
    assert login.status_code == 200, login.text
    body = login.json()
    return body["access_token"], body["refresh_token"]


# 1. Authentication attacks
def test_authentication_rejects_bad_password_and_disabled_user(sec_client: TestClient) -> None:
    email = "auth_attack@example.com"
    _register_and_login(sec_client, email)

    bad = sec_client.post("/v1/auth/login", json={"identifier": email, "password": "WrongPassword123"})
    assert bad.status_code == 401

    with db_module.SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        user.status = "disabled"
        db.commit()

    disabled_login = sec_client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPass#2026"}
    )
    assert disabled_login.status_code == 403


# 2. Authorization bypass
def test_authorization_required_on_protected_endpoints(sec_client: TestClient) -> None:
    assert sec_client.get("/v1/users/me").status_code == 401
    assert sec_client.get("/v1/connections").status_code == 401
    assert sec_client.get("/v1/users/me", headers={"Authorization": "Basic abc"}).status_code == 401


# 3 & 4. IDOR and cross-user access
def test_idor_cross_user_connection_access_blocked(sec_client: TestClient) -> None:
    token_a, _ = _register_and_login(sec_client, "user_a@example.com")
    token_b, _ = _register_and_login(sec_client, "user_b@example.com")

    created = sec_client.post(
        "/v1/connections",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"provider_id": "demo_synthetic", "account_label": "acct_tok_demo_001"},
    )
    assert created.status_code == 201, created.text
    conn_id = created.json()["id"]

    # User B must not read or disconnect User A's connection
    get_b = sec_client.get(
        f"/v1/connections/{conn_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert get_b.status_code == 403

    del_b = sec_client.delete(
        f"/v1/connections/{conn_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert del_b.status_code == 403


# 5. Privilege escalation
def test_privilege_escalation_customer_blocked_from_analyst_routes(sec_client: TestClient) -> None:
    token, _ = _register_and_login(sec_client, "customer_priv@example.com")
    resp = sec_client.post(
        f"/v1/intel/indicators/{uuid.uuid4()}/link-case",
        headers={"Authorization": f"Bearer {token}"},
        json={"case_id": str(uuid.uuid4())},
    )
    assert resp.status_code == 403


# 6. SQL injection
def test_sql_injection_payloads_handled_safely(sec_client: TestClient) -> None:
    sqli_resp = sec_client.post(
        "/v1/auth/login",
        json={"identifier": "admin@example.com' OR '1'='1", "password": "' OR 1=1 --"},
    )
    assert sqli_resp.status_code == 401


# 7. SSRF & DNS rebinding
def test_ssrf_and_dns_rebinding_blocked() -> None:
    allowed = frozenset({"intel.example.org"})

    with pytest.raises(ArthaError) as exc_http:
        validate_outbound_endpoint("http://intel.example.org/feed", allowed_hosts=allowed)
    assert exc_http.value.status_code == 403

    with pytest.raises(ArthaError) as exc_host:
        validate_outbound_endpoint("https://evil.attacker.tld/feed", allowed_hosts=allowed)
    assert exc_host.value.status_code == 403

    def _private_dns(_host: str, _port: int) -> list[tuple[object, ...]]:
        return [(2, 1, 6, "", ("169.254.169.254", 443))]

    with pytest.raises(ArthaError) as exc_rebind:
        validate_outbound_endpoint(
            "https://intel.example.org/feed", allowed_hosts=allowed, resolver=_private_dns
        )
    assert exc_rebind.value.code == "PROVIDER_DNS_REBINDING_BLOCKED"


# 8. File upload attacks
def test_malicious_evidence_uploads_rejected_and_traversal_sanitized(tmp_path: Path) -> None:
    case_id = uuid.uuid4()

    with pytest.raises(ValueError, match="Executable or script"):
        validate_and_store_evidence_file(
            case_id=case_id,
            original_filename="payload.txt",
            content_type="text/plain",
            content=b"MZ\x90\x00executable",
            storage_root=tmp_path,
        )

    with pytest.raises(ValueError, match="prohibited active script"):
        validate_and_store_evidence_file(
            case_id=case_id,
            original_filename="bad.pdf",
            content_type="application/pdf",
            content=b"%PDF-1.4\n/JavaScript (alert(1))\n%%EOF",
            storage_root=tmp_path,
        )

    with pytest.raises(ValueError, match="exceeds maximum size"):
        validate_and_store_evidence_file(
            case_id=case_id,
            original_filename="huge.txt",
            content_type="text/plain",
            content=b"A" * (MAX_EVIDENCE_BYTES + 1),
            storage_root=tmp_path,
        )

    assert ".." not in sanitize_download_filename("../../etc/passwd")


# 9. Encryption tampering
def test_encryption_tampering_detected_for_evidence_and_intel() -> None:
    aad = b"case-1:file.txt"
    sealed = bytearray(seal_evidence_envelope(b"sensitive evidence", aad=aad))
    sealed[-1] ^= 0xFF
    ok, plain = open_evidence_envelope(bytes(sealed), aad=aad)
    assert ok is False
    assert plain is None

    ok_wrong_aad, _ = open_evidence_envelope(
        seal_evidence_envelope(b"sensitive evidence", aad=aad), aad=b"other:file.txt"
    )
    assert ok_wrong_aad is False

    enc_intel = encrypt_sensitive_indicator_value("bank_account", "ACCT-99887766", aad="ind-1")
    assert enc_intel.startswith("AEAD1:")
    tampered_intel = enc_intel[:-2] + ("AA" if enc_intel[-2:] != "AA" else "BB")
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_sensitive_indicator_value(tampered_intel, aad="ind-1")


# 10. Key rotation & production fallback blocking
def test_key_rotation_and_prod_fallback_blocking(monkeypatch: pytest.MonkeyPatch) -> None:
    k1 = base64.b64encode(os.urandom(32)).decode("ascii")
    k2 = base64.b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setenv("ARTHA_INTEL_HMAC_KEYS", f'{{"k1": "{k1}", "k2": "{k2}"}}')
    monkeypatch.setenv("ARTHA_INTEL_HMAC_ACTIVE_KEY_ID", "k2")
    monkeypatch.setenv("ARTHA_INTEL_AEAD_KEYS", f'{{"a1": "{k1}"}}')
    monkeypatch.setenv("ARTHA_INTEL_AEAD_ACTIVE_KEY_ID", "a1")

    kr = get_intel_keyring()
    old_fp = compute_keyed_fingerprint("phone", "+919876543210", keyring=kr, key_id="k1")
    new_fp = compute_keyed_fingerprint("phone", "+919876543210", keyring=kr, key_id="k2")
    assert old_fp != new_fp
    assert old_fp in all_candidate_fingerprints("phone", "+919876543210", keyring=kr)

    monkeypatch.setenv("ARTHA_ENV", "production")
    monkeypatch.delenv("ARTHA_EVIDENCE_KEYS_JSON", raising=False)
    monkeypatch.delenv("ARTHA_EVIDENCE_MASTER_KEY", raising=False)
    with pytest.raises(RuntimeError):
        load_evidence_keyring()


# 11. Token misuse
def test_token_misuse_alg_none_and_refresh_reuse_revokes(sec_client: TestClient) -> None:
    _, refresh_1 = _register_and_login(sec_client, "token_misuse@example.com")

    alg_none = jwt.encode({"sub": str(uuid.uuid4()), "role": "admin", "type": "access"}, "", algorithm="none")
    assert (
        sec_client.get("/v1/users/me", headers={"Authorization": f"Bearer {alg_none}"}).status_code
        == 401
    )

    # Rotate once legitimately, then replay refresh_1 (reuse detection)
    rot = sec_client.post("/v1/auth/mobile/refresh", json={"refresh_token": refresh_1})
    assert rot.status_code == 200
    replay = sec_client.post("/v1/auth/mobile/refresh", json={"refresh_token": refresh_1})
    assert replay.status_code == 401


# 12. Rate-limit bypass
def test_rate_limit_enforced_and_ignores_spoofed_xff(sec_client: TestClient) -> None:
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    limiter.check("ip:1")
    limiter.check("ip:1")
    with pytest.raises(ArthaError) as exc:
        limiter.check("ip:1")
    assert exc.value.status_code == 429

    # Auth router rate limiter keys on request.client.host, not X-Forwarded-For
    auth_rate_limiter.reset()
    for i in range(30):
        resp = sec_client.post(
            "/v1/auth/login",
            headers={"X-Forwarded-For": f"203.0.113.{i}"},
            json={"identifier": "nobody@example.com", "password": "BadPassword123"},
        )
        assert resp.status_code == 401
    blocked = sec_client.post(
        "/v1/auth/login",
        headers={"X-Forwarded-For": "203.0.113.250"},
        json={"identifier": "nobody@example.com", "password": "BadPassword123"},
    )
    assert blocked.status_code == 429


# 13. Sensitive data exposure & defensive headers
def test_sensitive_data_redaction_and_security_headers(sec_client: TestClient) -> None:
    raw = "Authorization: Bearer super.secret.jwt password=MySecret99 account=123456789012"
    redacted = redact_sensitive_text(raw)
    assert "super.secret.jwt" not in redacted
    assert "MySecret99" not in redacted
    assert "123456789012" not in redacted
    assert "9012" in redacted

    health = sec_client.get("/v1/health")
    assert health.headers.get("X-Content-Type-Options") == "nosniff"
    assert health.headers.get("X-Frame-Options") == "DENY"
    assert health.headers.get("Cache-Control") == "no-store"
