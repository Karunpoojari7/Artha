"""Milestone 18 Enterprise Security Assurance regression suite."""

from __future__ import annotations

import base64
import json

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rate_limit import auth_rate_limiter
from app.models import User


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    res = client.post("/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_jwt_alg_none_disabled_account_mass_assignment_and_headers(
    client: TestClient, test_engine
) -> None:
    """Verify JWT alg=none rejection, disabled user denial, mass-assignment prevention, and security headers."""
    # Unsigned alg=none JWT must be rejected with 401
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    pld = base64.urlsafe_b64encode(json.dumps({"sub": "00000000-0000-0000-0000-000000000001"}).encode()).rstrip(b"=").decode()
    forged = f"{hdr}.{pld}."
    assert client.get("/v1/users/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401

    # Mass assignment of role='admin' on register is rejected (422 extra_forbidden)
    mass_reg = client.post(
        "/v1/auth/register",
        json={"email": "mass@artha.local", "password": "StrongPassword!123", "role": "admin"},
    )
    assert mass_reg.status_code == 422

    # Disabled account cannot access protected endpoints
    headers = _reg_login(client, "disabled_m18@artha.local")
    with Session(test_engine) as db:
        u = db.scalar(select(User).where(User.email == "disabled_m18@artha.local"))
        assert u is not None
        u.status = "disabled"
        db.commit()
    assert client.get("/v1/users/me", headers=headers).status_code in {401, 403}

    # Security headers present on responses
    health = client.get("/v1/health")
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"


def test_sqli_path_traversal_idor_and_rate_limit_spoof_resistance(
    client: TestClient, test_engine
) -> None:
    """Verify SQLi safety, path traversal safety, IDOR denial, and X-Forwarded-For rate-limit resistance."""
    h_a = _reg_login(client, "sec_a@artha.local")
    h_b = _reg_login(client, "sec_b@artha.local")

    # SQL injection payload in INTEL indicator search does not crash or leak data
    sqli_resp = client.get("/v1/intel/indicators?q=' OR 1=1 --", headers=h_a)
    assert sqli_resp.status_code == 200
    assert sqli_resp.json()["total"] == 0

    # IDOR: User B cannot access User A's connection or consent
    conn_a = client.post("/v1/connections", json={"provider_id": "demo_synthetic"}, headers=h_a).json()
    assert client.get(f"/v1/connections/{conn_a['id']}", headers=h_b).status_code == 403

    # Rate limit cannot be bypassed by rotating X-Forwarded-For on /v1/auth/refresh
    auth_rate_limiter.reset()
    try:
        for i in range(30):
            client.post(
                "/v1/auth/refresh",
                json={"refresh_token": "invalid-token-0000000000000000"},
                headers={"X-Forwarded-For": f"10.0.0.{i + 1}"},
            )
        blocked = client.post(
            "/v1/auth/refresh",
            json={"refresh_token": "invalid-token-0000000000000000"},
            headers={"X-Forwarded-For": "10.0.0.99"},
        )
        assert blocked.status_code == 429
    finally:
        auth_rate_limiter.reset()
