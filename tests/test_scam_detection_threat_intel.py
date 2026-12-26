"""Stage 06 threat-intelligence provider tests: responses, cache TTL, rate limits, timeouts, and failures."""

from __future__ import annotations

import socket
import time

import httpx
import pytest

from app.core.config import get_settings
from app.modules.artha_scam_detection.threat_intel_adapter import (
    GoogleWebRiskProvider,
    HttpThreatIntelProvider,
    UrlhausProvider,
    check_url_threat_intel,
    reset_threat_intel_cache,
)


def _mock_public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, type=0: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))
        ],
    )


def test_http_provider_valid_match_no_match_and_cache_ttl(monkeypatch: pytest.MonkeyPatch):
    reset_threat_intel_cache()
    _mock_public_dns(monkeypatch)
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        body = request.content.decode("utf-8")
        if "phish.example" in body:
            return httpx.Response(200, json={"matched": True, "reason": "Confirmed phishing host"})
        return httpx.Response(200, json={"matched": False})

    provider = HttpThreatIntelProvider(
        endpoint_url="https://intel.artha-provider.example/v1/lookup",
        allowed_hosts=frozenset({"intel.artha-provider.example"}),
        api_key="test-provider-key",
        transport=httpx.MockTransport(handler),
    )

    # 1. Known threat match + cache hit + expired cache
    hit = check_url_threat_intel(
        ascii_host="phish.example",
        url_fingerprint="fp-phish-1",
        provider_override=provider,
        cache_ttl_seconds=1,
    )
    assert hit.checked is True
    assert hit.status == "completed"
    assert hit.matches == 1
    assert hit.cache_hit is False
    assert call_count == 1

    cached = check_url_threat_intel(
        ascii_host="phish.example",
        url_fingerprint="fp-phish-1",
        provider_override=provider,
        cache_ttl_seconds=1,
    )
    assert cached.cache_hit is True
    assert call_count == 1

    time.sleep(1.05)
    expired = check_url_threat_intel(
        ascii_host="phish.example",
        url_fingerprint="fp-phish-1",
        provider_override=provider,
        cache_ttl_seconds=1,
    )
    assert expired.cache_hit is False
    assert call_count == 2

    # 2. No threat match
    clean = check_url_threat_intel(
        ascii_host="clean.example",
        url_fingerprint="fp-clean-1",
        provider_override=provider,
        cache_ttl_seconds=60,
    )
    assert clean.checked is True
    assert clean.status == "completed"
    assert clean.matches == 0


def test_http_provider_invalid_response_timeout_network_failure_and_missing_creds(
    monkeypatch: pytest.MonkeyPatch,
):
    reset_threat_intel_cache()
    _mock_public_dns(monkeypatch)

    # Missing credentials -> unavailable without crashing
    no_creds = HttpThreatIntelProvider(
        endpoint_url="https://intel.artha-provider.example/v1/lookup",
        allowed_hosts=frozenset({"intel.artha-provider.example"}),
        api_key="",
    )
    res_nc = check_url_threat_intel(
        ascii_host="any.example",
        url_fingerprint="fp-1",
        provider_override=no_creds,
    )
    assert res_nc.checked is False
    assert res_nc.status == "unavailable"

    # Invalid provider response -> unavailable
    bad_json_provider = HttpThreatIntelProvider(
        endpoint_url="https://intel.artha-provider.example/v1/lookup",
        allowed_hosts=frozenset({"intel.artha-provider.example"}),
        api_key="key",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"unexpected": 123})),
    )
    res_bad = check_url_threat_intel(
        ascii_host="any.example",
        url_fingerprint="fp-2",
        provider_override=bad_json_provider,
    )
    assert res_bad.status == "unavailable"

    # Timeout -> unavailable
    def timeout_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    timeout_provider = HttpThreatIntelProvider(
        endpoint_url="https://intel.artha-provider.example/v1/lookup",
        allowed_hosts=frozenset({"intel.artha-provider.example"}),
        api_key="key",
        max_retries=0,
        transport=httpx.MockTransport(timeout_handler),
    )
    res_to = check_url_threat_intel(
        ascii_host="any.example",
        url_fingerprint="fp-3",
        provider_override=timeout_provider,
    )
    assert res_to.status == "unavailable"

    # Network failure -> unavailable
    def net_err_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    net_provider = HttpThreatIntelProvider(
        endpoint_url="https://intel.artha-provider.example/v1/lookup",
        allowed_hosts=frozenset({"intel.artha-provider.example"}),
        api_key="key",
        max_retries=0,
        transport=httpx.MockTransport(net_err_handler),
    )
    res_net = check_url_threat_intel(
        ascii_host="any.example",
        url_fingerprint="fp-4",
        provider_override=net_provider,
    )
    assert res_net.status == "unavailable"


def test_provider_rate_limit_and_disabled_state(monkeypatch: pytest.MonkeyPatch):
    reset_threat_intel_cache()
    # Rate limit exceeded -> degraded
    ok1 = check_url_threat_intel(
        ascii_host="example.org",
        url_fingerprint="fp-rl-1",
        rate_limit_per_min=1,
        cache_ttl_seconds=0,
    )
    assert ok1.status == "completed"

    rl_hit = check_url_threat_intel(
        ascii_host="example.net",
        url_fingerprint="fp-rl-2",
        rate_limit_per_min=1,
        cache_ttl_seconds=0,
    )
    assert rl_hit.checked is False
    assert rl_hit.status == "degraded"

    # Disabled provider -> skipped
    monkeypatch.setenv("ARTHA_SCAM_THREAT_INTEL_PROVIDER", "disabled")
    get_settings.cache_clear()
    try:
        disabled = check_url_threat_intel(ascii_host="example.com", url_fingerprint="fp-dis")
        assert disabled.checked is False
        assert disabled.status == "skipped"
    finally:
        get_settings.cache_clear()


def test_google_web_risk_provider_states_and_header_key(monkeypatch: pytest.MonkeyPatch):
    reset_threat_intel_cache()
    _mock_public_dns(monkeypatch)

    seen_headers: dict[str, str] = {}
    seen_url: str = ""

    def threat_handler(req: httpx.Request) -> httpx.Response:
        nonlocal seen_url
        seen_url = str(req.url)
        seen_headers.update({k.lower(): v for k, v in req.headers.items()})
        return httpx.Response(200, json={"threat": {"threatTypes": ["SOCIAL_ENGINEERING"]}})

    wr_threat = GoogleWebRiskProvider(
        api_key="test-wr-secret",
        transport=httpx.MockTransport(threat_handler),
    )
    res_hit = check_url_threat_intel(
        ascii_host="phish.example",
        url_fingerprint="fp-wr-1",
        canonical_url="https://phish.example/login",
        provider_override=wr_threat,
    )
    assert res_hit.checked is True
    assert res_hit.status == "completed"
    assert res_hit.matches == 1
    assert res_hit.is_synthetic is False
    assert "SOCIAL_ENGINEERING" in res_hit.matched_reasons[0]
    assert seen_headers.get("x-goog-api-key") == "test-wr-secret"
    assert "test-wr-secret" not in seen_url

    # Clean lookup ({} response)
    wr_clean = GoogleWebRiskProvider(
        api_key="test-wr-secret",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={})),
    )
    res_clean = check_url_threat_intel(
        ascii_host="clean.example",
        url_fingerprint="fp-wr-2",
        provider_override=wr_clean,
    )
    assert res_clean.checked is True
    assert res_clean.status == "completed"
    assert res_clean.matches == 0

    # Quota exceeded (HTTP 429) -> degraded, not clean
    wr_quota = GoogleWebRiskProvider(
        api_key="test-wr-secret",
        transport=httpx.MockTransport(lambda _: httpx.Response(429, json={"error": {"code": 429}})),
    )
    res_quota = check_url_threat_intel(
        ascii_host="quota.example",
        url_fingerprint="fp-wr-3",
        provider_override=wr_quota,
    )
    assert res_quota.checked is False
    assert res_quota.status == "degraded"

    # Missing key -> unavailable, not clean
    wr_missing = GoogleWebRiskProvider(api_key="")
    res_missing = check_url_threat_intel(
        ascii_host="missing.example",
        url_fingerprint="fp-wr-4",
        provider_override=wr_missing,
    )
    assert res_missing.checked is False
    assert res_missing.status == "unavailable"


def test_urlhaus_provider_all_states_and_auth_header(monkeypatch: pytest.MonkeyPatch):
    reset_threat_intel_cache()
    _mock_public_dns(monkeypatch)

    seen_headers: dict[str, str] = {}
    seen_body: str = ""

    def ok_handler(req: httpx.Request) -> httpx.Response:
        nonlocal seen_body
        seen_headers.update({k.lower(): v for k, v in req.headers.items()})
        seen_body = req.content.decode("utf-8", errors="replace")
        return httpx.Response(
            200,
            json={"query_status": "ok", "threat": "malware_download", "url_status": "online"},
        )

    uh_hit = UrlhausProvider(
        auth_key="test-uh-secret",
        transport=httpx.MockTransport(ok_handler),
    )
    res_hit = check_url_threat_intel(
        ascii_host="malware.example",
        url_fingerprint="fp-uh-1",
        canonical_url="http://malware.example/payload.exe",
        provider_override=uh_hit,
    )
    assert res_hit.checked is True
    assert res_hit.status == "completed"
    assert res_hit.matches == 1
    assert res_hit.is_synthetic is False
    assert "URLhaus confirmed malware URL" in res_hit.matched_reasons[0]
    assert seen_headers.get("auth-key") == "test-uh-secret"
    assert "url=" in seen_body

    # no_results -> clean lookup (not malicious)
    uh_clean = UrlhausProvider(
        auth_key="test-uh-secret",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"query_status": "no_results"})),
    )
    res_clean = check_url_threat_intel(
        ascii_host="clean.example",
        url_fingerprint="fp-uh-2",
        provider_override=uh_clean,
    )
    assert res_clean.checked is True
    assert res_clean.status == "completed"
    assert res_clean.matches == 0

    # Auth failure (401) -> unavailable
    uh_auth = UrlhausProvider(
        auth_key="bad-key",
        transport=httpx.MockTransport(lambda _: httpx.Response(401, json={"query_status": "unauthorized"})),
    )
    res_auth = check_url_threat_intel(
        ascii_host="auth.example",
        url_fingerprint="fp-uh-3",
        provider_override=uh_auth,
    )
    assert res_auth.checked is False
    assert res_auth.status == "unavailable"

    # Rate limit (429) -> degraded
    uh_rl = UrlhausProvider(
        auth_key="test-uh-secret",
        transport=httpx.MockTransport(lambda _: httpx.Response(429, json={})),
    )
    res_rl = check_url_threat_intel(
        ascii_host="rl.example",
        url_fingerprint="fp-uh-4",
        provider_override=uh_rl,
    )
    assert res_rl.checked is False
    assert res_rl.status == "degraded"

    # Timeout -> unavailable
    def uh_timeout(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    uh_to = UrlhausProvider(
        auth_key="test-uh-secret",
        max_retries=0,
        transport=httpx.MockTransport(uh_timeout),
    )
    res_to = check_url_threat_intel(
        ascii_host="to.example",
        url_fingerprint="fp-uh-5",
        provider_override=uh_to,
    )
    assert res_to.checked is False
    assert res_to.status == "unavailable"
