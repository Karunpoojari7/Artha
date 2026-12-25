"""Stage 08 integration tests for /v1/scam-analysis/* endpoints, ownership, auth, and errors."""

from __future__ import annotations

from app.modules.artha_scam_detection.router import scam_scan_rate_limiter
from fastapi.testclient import TestClient


def _register_and_login(client: TestClient, email: str) -> str:
    reg = client.post(
        "/v1/auth/register",
        json={"email": email, "password": "StrongPassword!2026", "display_name": "Stage8 User"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/v1/auth/login",
        json={"identifier": email, "password": "StrongPassword!2026"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def test_scam_analysis_stage08_routes_auth_ownership_and_combined(client: TestClient):
    scam_scan_rate_limiter.reset()
    # Unauthenticated blocked
    assert client.post("/v1/scam-analysis/url", json={"url": "https://example.com"}).status_code == 401
    assert client.get("/v1/scam-analysis/history").status_code == 401

    token_a = _register_and_login(client, "s8a@artha.local")
    token_b = _register_and_login(client, "s8b@artha.local")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 1. POST /v1/scam-analysis/url
    r_url = client.post(
        "/v1/scam-analysis/url",
        json={"url": "https://sbi-kyc-update.example/login"},
        headers=headers_a,
    )
    assert r_url.status_code == 200
    assert r_url.json()["risk_level"] == "critical"
    assert r_url.json()["uncertainty_statement"]

    # 2. POST /v1/scam-analysis/message
    r_msg = client.post(
        "/v1/scam-analysis/message",
        json={"message_text": "Share OTP immediately to prevent KYC suspension", "channel": "sms"},
        headers=headers_a,
    )
    assert r_msg.status_code == 200
    assert r_msg.json()["risk_level"] in {"high", "critical"}

    # 3. POST /v1/scam-analysis/combined
    r_comb = client.post(
        "/v1/scam-analysis/combined",
        json={
            "message_text": "Your KYC is blocked tonight",
            "url": "https://hdfc-pan-verify.example/unlock",
            "channel": "whatsapp",
        },
        headers=headers_a,
    )
    assert r_comb.status_code == 200
    assert r_comb.json()["scan_type"] == "combined"

    # 4. GET /v1/scam-analysis/history (user isolation)
    hist_a = client.get("/v1/scam-analysis/history", headers=headers_a)
    assert hist_a.status_code == 200
    assert hist_a.json()["total"] == 3

    hist_b = client.get("/v1/scam-analysis/history", headers=headers_b)
    assert hist_b.status_code == 200
    assert hist_b.json()["total"] == 0

    # 5. POST /v1/scam-analysis/feedback (IDOR blocked for user B, allowed for owner A)
    scan_id = r_url.json()["scan_id"]
    idor_fb = client.post(
        "/v1/scam-analysis/feedback",
        json={"scan_id": scan_id, "label": "confirmed_scam"},
        headers=headers_b,
    )
    assert idor_fb.status_code == 403

    ok_fb = client.post(
        "/v1/scam-analysis/feedback",
        json={"scan_id": scan_id, "label": "confirmed_scam"},
        headers=headers_a,
    )
    assert ok_fb.status_code == 201
    assert ok_fb.json()["scan_id"] == scan_id

    # Verify scan detail restores reason_codes and uncertainty_statement
    detail = client.get(f"/v1/scam-detection/scans/{scan_id}", headers=headers_a)
    assert detail.status_code == 200
    assert detail.json()["uncertainty_statement"]
    assert len(detail.json()["reason_codes"]) >= 1
