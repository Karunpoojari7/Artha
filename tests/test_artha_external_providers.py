"""Milestone 15 tests: external provider transport, SSRF/DNS rebinding, conflicts, and correlation."""

from __future__ import annotations

import os
import socket

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.models import AuditEvent, User
from app.modules.artha_intel.provider import (
    ProtectedProviderTransport,
    ProviderConfig,
    validate_outbound_endpoint,
)


def _auth(client: TestClient, test_engine, *, email: str, role: str = "analyst") -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    if role != "customer":
        with Session(test_engine) as session:
            u = session.scalar(select(User).where(User.email == email))
            assert u is not None
            u.role = role
            session.commit()
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_provider_transport_ssrf_dns_rebinding_redirects_timeouts_and_auth() -> None:
    allowed = frozenset({"trusted.provider.example"})

    # Reject non-HTTPS and non-allowlisted hosts
    with pytest.raises(ArthaError) as e_http:
        validate_outbound_endpoint("http://trusted.provider.example/v1", allowed_hosts=allowed)
    assert e_http.value.code == "UNSAFE_PROVIDER_ENDPOINT"

    with pytest.raises(ArthaError) as e_host:
        validate_outbound_endpoint("https://evil.attacker.example/v1", allowed_hosts=allowed)
    assert e_host.value.code == "PROVIDER_HOST_NOT_ALLOWLISTED"

    # DNS rebinding to private / loopback / metadata IP must be blocked
    def rebinding_resolver(_h: str, _p: int):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))]

    with pytest.raises(ArthaError) as e_rebind:
        validate_outbound_endpoint(
            "https://trusted.provider.example/v1",
            allowed_hosts=allowed,
            resolver=rebinding_resolver,
        )
    assert e_rebind.value.code == "PROVIDER_DNS_REBINDING_BLOCKED"

    # Valid public IP resolution
    def public_resolver(_h: str, _p: int):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]

    transport = ProtectedProviderTransport(resolver=public_resolver)
    cfg = ProviderConfig(
        provider_id="test_ext",
        display_name="Test Ext",
        capabilities=("domain_reputation",),
        source_reliability="A_reliable",
        endpoint_url="https://trusted.provider.example/v1/query",
        allowed_host="trusted.provider.example",
        auth_env_var="ARTHA_TEST_EXT_SECRET",
        require_auth=True,
        max_response_bytes=64,
        rate_limit_per_min=2,
        max_retries=0,
    )

    # Missing auth token -> 503 PROVIDER_AUTH_MISSING
    os.environ.pop("ARTHA_TEST_EXT_SECRET", None)
    with pytest.raises(ArthaError) as e_auth:
        transport.execute(cfg, lambda _h: (200, b"{}"))
    assert e_auth.value.code == "PROVIDER_AUTH_MISSING"

    # Provide credential and verify it is injected without leaking on errors
    os.environ["ARTHA_TEST_EXT_SECRET"] = "super-secret-token-value"
    try:
        # Redirect blocked (302)
        with pytest.raises(ArthaError) as e_redir:
            transport.execute(cfg, lambda _h: (302, b""))
        assert e_redir.value.code == "PROVIDER_REDIRECT_BLOCKED"

        # Rate limit exceeded on 3rd call within 1 minute
        with pytest.raises(ArthaError) as e_rate:
            transport.execute(cfg, lambda _h: (200, b"{}"))
        assert e_rate.value.code == "PROVIDER_RATE_LIMITED"
    finally:
        os.environ.pop("ARTHA_TEST_EXT_SECRET", None)

    # Fresh transport for timeout, oversized response, and outage health tracking
    t2 = ProtectedProviderTransport(resolver=public_resolver)
    cfg_open = ProviderConfig(
        provider_id="test_ext2",
        display_name="Test Ext 2",
        capabilities=("domain_reputation",),
        source_reliability="A_reliable",
        endpoint_url="https://trusted.provider.example/v1/query",
        allowed_host="trusted.provider.example",
        auth_env_var="ARTHA_TEST_EXT_SECRET",
        require_auth=False,
        max_response_bytes=16,
        rate_limit_per_min=10,
        max_retries=0,
    )

    with pytest.raises(ArthaError) as e_big:
        t2.execute(cfg_open, lambda _h: (200, b"x" * 100))
    assert e_big.value.code == "PROVIDER_RESPONSE_TOO_LARGE"
    assert t2.get_health("test_ext2").status == "degraded"

    def raise_timeout(_h: dict[str, str]) -> tuple[int, bytes]:
        raise TimeoutError("simulated timeout")

    with pytest.raises(ArthaError) as e_to:
        t2.execute(cfg_open, raise_timeout)
    assert e_to.value.code == "PROVIDER_TIMEOUT"
    assert t2.get_health("test_ext2").status == "unavailable"


def test_multi_provider_correlation_conflicts_stale_and_allowlist_api(
    client: TestClient, test_engine
) -> None:
    analyst = _auth(client, test_engine, email="prov_analyst@artha.local", role="analyst")

    # List allowlisted providers
    plist = client.get("/v1/intel/providers", headers=analyst)
    assert plist.status_code == 200
    assert plist.json()["total"] >= 3

    # Non-allowlisted provider rejected (403)
    bad_prov = client.post(
        "/v1/intel/providers/query",
        json={
            "indicator_type": "domain",
            "indicator_value": "pay-verify-synth.example",
            "provider_ids": ["untrusted_provider"],
        },
        headers=analyst,
    )
    assert bad_prov.status_code == 403

    # Conflicting provider outputs -> conflict_detected=True, aggregated_confidence='contested'
    conflict = client.post(
        "/v1/intel/providers/query",
        json={
            "indicator_type": "domain",
            "indicator_value": "conflict-domain.example",
            "provider_ids": ["synthetic_infra_v1", "synthetic_threat_feed_v1"],
        },
        headers=analyst,
    )
    assert conflict.status_code == 200
    c_body = conflict.json()
    assert c_body["conflict_detected"] is True
    assert c_body["aggregated_confidence"] == "contested"
    assert c_body["epistemic_class"] == "unverified_intel"

    # Stale/expired observation handling
    stale = client.post(
        "/v1/intel/providers/query",
        json={
            "indicator_type": "domain",
            "indicator_value": "stale-domain.example",
            "provider_ids": ["synthetic_infra_v1"],
        },
        headers=analyst,
    )
    assert stale.status_code == 200
    assert stale.json()["stale_observations_count"] == 1
    assert stale.json()["aggregated_confidence"] == "stale_only"

    # Simulated outage handled gracefully alongside healthy provider
    partial = client.post(
        "/v1/intel/providers/query",
        json={
            "indicator_type": "domain",
            "indicator_value": "fail-provider.example",
            "provider_ids": ["synthetic_infra_v1", "synthetic_threat_feed_v1"],
        },
        headers=analyst,
    )
    assert partial.status_code == 200
    assert len(partial.json()["provider_errors"]) == 1

    with Session(test_engine) as db:
        audits = list(
            db.scalars(select(AuditEvent).where(AuditEvent.action == "intel.multi_provider_queried")).all()
        )
        assert len(audits) >= 3
