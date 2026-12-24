"""Enterprise security regression tests (Milestone 12)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.core.rate_limit import SlidingWindowRateLimiter, auth_rate_limiter
from app.models.base import User
from app.modules.artha_guard.security import hash_password


def test_rate_limiter_enforces_429() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60)
    for _ in range(3):
        limiter.check("k1")
    try:
        limiter.check("k1")
        raise AssertionError("Expected RATE_LIMIT_EXCEEDED")
    except ArthaError as exc:
        assert exc.status_code == 429


def test_login_rate_limit_and_security_headers(client: TestClient) -> None:
    auth_rate_limiter.reset()
    resp = client.get("/v1/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Cache-Control") == "no-store"
    assert resp.headers.get("X-Correlation-ID")

    # Exhaust login rate limit for a specific synthetic identifier
    for _ in range(30):
        r = client.post(
            "/v1/auth/login",
            json={"identifier": "brute@artha.in", "password": "wrongpassword"},
        )
        assert r.status_code == 401
        assert "traceback" not in r.text.lower()
    blocked = client.post(
        "/v1/auth/login",
        json={"identifier": "brute@artha.in", "password": "wrongpassword"},
    )
    assert blocked.status_code == 429
    auth_rate_limiter.reset()


def test_ops_metrics_rbac_and_disabled_account_revocation(
    client: TestClient, test_engine: Engine
) -> None:
    # Customer registration cannot escalate to admin
    reg = client.post(
        "/v1/auth/register",
        json={
            "email": "sec_cust@artha.in",
            "password": "SecCustomer!123",
            "display_name": "Sec Cust",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["role"] == "customer"

    cust_login = client.post(
        "/v1/auth/login",
        json={"identifier": "sec_cust@artha.in", "password": "SecCustomer!123"},
    )
    cust_hdr = {"Authorization": f"Bearer {cust_login.json()['access_token']}"}
    assert client.get("/v1/ops/metrics", headers=cust_hdr).status_code == 403

    # Seed analyst and verify access to /v1/ops/metrics
    with Session(test_engine) as db:
        db.add(
            User(
                email="sec_analyst@artha.in",
                display_name="Sec Analyst",
                password_hash=hash_password("SecAnalyst!123"),
                role="analyst",
                status="active",
            )
        )
        db.commit()

    an_login = client.post(
        "/v1/auth/mobile/login",
        json={"identifier": "sec_analyst@artha.in", "password": "SecAnalyst!123"},
    )
    an_tokens = an_login.json()
    an_hdr = {"Authorization": f"Bearer {an_tokens['access_token']}"}
    metrics_resp = client.get("/v1/ops/metrics", headers=an_hdr)
    assert metrics_resp.status_code == 200
    assert "http_requests_total" in metrics_resp.json()["metrics"]

    # Account disablement immediately blocks access & refresh
    with Session(test_engine) as db:
        u = db.query(User).filter(User.email == "sec_analyst@artha.in").first()
        assert u is not None
        u.status = "disabled"
        db.commit()

    assert client.get("/v1/users/me", headers=an_hdr).status_code == 401
    assert (
        client.post("/v1/auth/mobile/refresh", json={"refresh_token": an_tokens["refresh_token"]}).status_code
        == 401
    )
