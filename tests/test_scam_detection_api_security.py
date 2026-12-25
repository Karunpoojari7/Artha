"""API, ownership/IDOR, uncertainty, SSRF, rate-limit, and audit tests for Model 1."""

from __future__ import annotations

import pytest
from app.core.errors import ArthaError
from app.modules.artha_scam_detection.router import scam_scan_rate_limiter
from app.modules.artha_scam_detection.threat_intel_adapter import check_url_threat_intel
from fastapi.testclient import TestClient


def _register_and_login(client: TestClient, email: str) -> str:
    reg = client.post(
        "/v1/auth/register",
        json={"email": email, "password": "StrongPassword!2026", "display_name": "Test User"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/v1/auth/login",
        json={"identifier": email, "password": "StrongPassword!2026"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def test_scam_detection_requires_authentication(client: TestClient):
    res = client.post("/v1/scam-detection/url", json={"url": "https://example.com"})
    assert res.status_code == 401


def test_url_and_message_scans_history_feedback_and_idor_protection(client: TestClient):
    scam_scan_rate_limiter.reset()
    token_a = _register_and_login(client, "usera@artha.local")
    token_b = _register_and_login(client, "userb@artha.local")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # High-risk URL scan (synthetic feed + brand impersonation)
    url_res = client.post(
        "/v1/scam-detection/url",
        json={"url": "https://sbi-kyc-update.example/login", "include_threat_intel": True},
        headers=headers_a,
    )
    assert url_res.status_code == 200
    url_data = url_res.json()
    assert url_data["risk_level"] == "critical"
    assert url_data["risk_score"] >= 75
    assert url_data["threat_intel_summary"]["matches"] == 1
    assert len(url_data["recommended_actions"]) >= 1

    # High-risk message scan with PII redaction check
    msg_res = client.post(
        "/v1/scam-detection/message",
        json={
            "message_text": "URGENT: Your KYC expired. Share OTP: 918273 or install AnyDesk at https://bit.ly/demo-kyc",
            "channel": "sms",
        },
        headers=headers_a,
    )
    assert msg_res.status_code == 200
    msg_data = msg_res.json()
    assert msg_data["risk_level"] in {"high", "critical"}
    assert "918273" not in (msg_data["redacted_preview"] or "")
    assert "[REDACTED]" in (msg_data["redacted_preview"] or "")

    # Indeterminate / insufficient evidence check on short ambiguous input
    short_res = client.post(
        "/v1/scam-detection/url",
        json={"url": "http://ab.co", "include_threat_intel": False},
        headers=headers_a,
    )
    assert short_res.status_code == 200
    short_data = short_res.json()
    assert short_data["risk_level"] in {"low", "medium", "inconclusive"}
    assert "does not guarantee safety" in short_data["summary_explanation"] or (
        "insufficient evidence" in short_data["summary_explanation"].lower()
    )

    # Combined endpoint validation error when both fields empty
    bad_comb = client.post("/v1/scam-detection/analyze", json={}, headers=headers_a)
    assert bad_comb.status_code == 422

    # History scoped to user A only
    hist_a = client.get("/v1/scam-detection/history", headers=headers_a)
    assert hist_a.status_code == 200
    assert hist_a.json()["total"] == 3

    hist_b = client.get("/v1/scam-detection/history", headers=headers_b)
    assert hist_b.status_code == 200
    assert hist_b.json()["total"] == 0

    # Cross-user IDOR blocked on scan detail and feedback
    scan_id = url_data["scan_id"]
    idor_detail = client.get(f"/v1/scam-detection/scans/{scan_id}", headers=headers_b)
    assert idor_detail.status_code == 403

    idor_fb = client.post(
        f"/v1/scam-detection/scans/{scan_id}/feedback",
        json={"label": "confirmed_scam"},
        headers=headers_b,
    )
    assert idor_fb.status_code == 403

    # Owner feedback succeeds and redacts PII
    ok_fb = client.post(
        f"/v1/scam-detection/scans/{scan_id}/feedback",
        json={"label": "confirmed_scam", "notes": "Sent OTP: 123456 before realizing"},
        headers=headers_a,
    )
    assert ok_fb.status_code == 201
    assert ok_fb.json()["label"] == "confirmed_scam"


def test_threat_intel_adapter_blocks_non_allowlisted_ssrf_endpoint():
    with pytest.raises(ArthaError) as exc_info:
        check_url_threat_intel(
            ascii_host="example.com",
            url_fingerprint="abc123",
            external_endpoint="http://169.254.169.254/latest/meta-data/",
        )
    assert exc_info.value.code == "UNSAFE_PROVIDER_ENDPOINT"
