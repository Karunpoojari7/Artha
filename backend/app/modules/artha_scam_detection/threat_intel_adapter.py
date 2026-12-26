"""Threat-intelligence provider abstraction, TTL cache, rate/timeout controls, and SSRF guards."""

from __future__ import annotations

import logging
import threading
import time
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, replace
from datetime import UTC, datetime

import httpx

from app.core.config import get_settings
from app.modules.artha_intel.provider import validate_outbound_endpoint

logger = logging.getLogger("artha.scam_detection.threat_intel")

# Deterministic synthetic domain/URL reputation dataset for automated tests & local dev only.
_SYNTHETIC_MALICIOUS_HOSTS = frozenset(
    {
        "sbi-kyc-update.example",
        "hdfc-pan-verify.example",
        "npci-refund-claim.example",
        "electricity-bill-cut.example",
        "rbi-digital-arrest.example",
    }
)


@dataclass(frozen=True)
class ThreatIntelSummary:
    checked: bool
    status: str  # completed | skipped | degraded | unavailable
    matches: int
    provider_ids: tuple[str, ...]
    matched_reasons: tuple[str, ...]
    is_synthetic: bool = True
    cache_hit: bool = False
    checked_at: datetime | None = None
    freshness_seconds: int = 0


class ScamThreatIntelProvider(ABC):
    provider_id: str
    is_synthetic: bool

    @abstractmethod
    def lookup(
        self, *, ascii_host: str, url_fingerprint: str, canonical_url: str | None = None
    ) -> ThreatIntelSummary:
        """Query threat intelligence using minimal host/fingerprint or canonical URL."""


class SyntheticMockThreatIntelProvider(ScamThreatIntelProvider):
    provider_id = "artha_synthetic_url_rep"
    is_synthetic = True

    def lookup(
        self, *, ascii_host: str, url_fingerprint: str, canonical_url: str | None = None
    ) -> ThreatIntelSummary:
        _ = url_fingerprint[:16]
        now = datetime.now(UTC)
        if ascii_host in _SYNTHETIC_MALICIOUS_HOSTS:
            return ThreatIntelSummary(
                checked=True,
                status="completed",
                matches=1,
                provider_ids=(self.provider_id,),
                matched_reasons=(f"Host '{ascii_host}' matched synthetic phishing indicator feed.",),
                is_synthetic=True,
                cache_hit=False,
                checked_at=now,
                freshness_seconds=0,
            )
        return ThreatIntelSummary(
            checked=True,
            status="completed",
            matches=0,
            provider_ids=(self.provider_id,),
            matched_reasons=(),
            is_synthetic=True,
            cache_hit=False,
            checked_at=now,
            freshness_seconds=0,
        )


class HttpThreatIntelProvider(ScamThreatIntelProvider):
    """Allowlisted HTTPS threat-intel client sending only fingerprint prefix & canonical host."""

    provider_id = "external_http_threat_intel"
    is_synthetic = False

    def __init__(
        self,
        *,
        endpoint_url: str,
        allowed_hosts: frozenset[str],
        api_key: str,
        timeout_seconds: float = 2.0,
        max_retries: int = 1,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.endpoint_url = endpoint_url
        self.allowed_hosts = allowed_hosts
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.transport = transport

    def lookup(
        self, *, ascii_host: str, url_fingerprint: str, canonical_url: str | None = None
    ) -> ThreatIntelSummary:
        now = datetime.now(UTC)
        if not self.api_key or not self.endpoint_url:
            return ThreatIntelSummary(
                checked=False,
                status="unavailable",
                matches=0,
                provider_ids=(self.provider_id,),
                matched_reasons=(),
                is_synthetic=False,
                checked_at=now,
            )

        validate_outbound_endpoint(self.endpoint_url, allowed_hosts=self.allowed_hosts)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        payload = {"host": ascii_host, "sha256_prefix": url_fingerprint[:16]}

        last_exc: Exception | None = None
        for _ in range(self.max_retries + 1):
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds,
                    follow_redirects=False,
                    transport=self.transport,
                ) as client:
                    resp = client.post(self.endpoint_url, json=payload, headers=headers)
                if resp.status_code == 429:
                    return ThreatIntelSummary(
                        checked=False,
                        status="degraded",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                if resp.status_code >= 400:
                    return ThreatIntelSummary(
                        checked=False,
                        status="unavailable",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                data = resp.json()
                if not isinstance(data, dict) or "matched" not in data or not isinstance(data["matched"], bool):
                    return ThreatIntelSummary(
                        checked=False,
                        status="unavailable",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                matched = bool(data["matched"])
                reason = str(data.get("reason") or "External threat-intel match")
                return ThreatIntelSummary(
                    checked=True,
                    status="completed",
                    matches=1 if matched else 0,
                    provider_ids=(self.provider_id,),
                    matched_reasons=(reason,) if matched else (),
                    is_synthetic=False,
                    cache_hit=False,
                    checked_at=now,
                    freshness_seconds=0,
                )
            except (httpx.TimeoutException, httpx.HTTPError, ValueError) as exc:
                last_exc = exc

        logger.warning(
            "Threat-intel provider lookup failed (%s)",
            type(last_exc).__name__ if last_exc else "UnknownError",
        )
        return ThreatIntelSummary(
            checked=False,
            status="unavailable",
            matches=0,
            provider_ids=(self.provider_id,),
            matched_reasons=(),
            is_synthetic=False,
            checked_at=now,
        )


class GoogleWebRiskProvider(ScamThreatIntelProvider):
    """Google Web Risk Lookup API (uris:search) provider using X-Goog-Api-Key header."""

    provider_id = "google_web_risk"
    is_synthetic = False
    _DEFAULT_THREAT_TYPES = ("MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE")

    def __init__(
        self,
        *,
        api_key: str,
        endpoint_url: str = "https://webrisk.googleapis.com/v1/uris:search",
        timeout_seconds: float = 3.0,
        max_retries: int = 1,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.endpoint_url = endpoint_url.strip()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.transport = transport

    def lookup(
        self, *, ascii_host: str, url_fingerprint: str, canonical_url: str | None = None
    ) -> ThreatIntelSummary:
        _ = url_fingerprint[:16]
        now = datetime.now(UTC)
        if not self.api_key or not self.endpoint_url:
            return ThreatIntelSummary(
                checked=False,
                status="unavailable",
                matches=0,
                provider_ids=(self.provider_id,),
                matched_reasons=(),
                is_synthetic=False,
                checked_at=now,
            )

        validate_outbound_endpoint(
            self.endpoint_url,
            allowed_hosts=frozenset({"webrisk.googleapis.com"}),
        )
        target_uri = canonical_url or f"https://{ascii_host}/"
        params: list[tuple[str, str]] = [("uri", target_uri)]
        for tt in self._DEFAULT_THREAT_TYPES:
            params.append(("threatTypes", tt))
        headers = {
            "X-Goog-Api-Key": self.api_key,
            "Accept": "application/json",
        }

        last_exc: Exception | None = None
        for _ in range(self.max_retries + 1):
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds,
                    follow_redirects=False,
                    transport=self.transport,
                ) as client:
                    resp = client.get(self.endpoint_url, params=params, headers=headers)
                if resp.status_code == 429:
                    logger.warning("Google Web Risk quota/rate-limit hit (HTTP 429)")
                    return ThreatIntelSummary(
                        checked=False,
                        status="degraded",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                if resp.status_code >= 400:
                    logger.warning("Google Web Risk lookup error status=%s", resp.status_code)
                    return ThreatIntelSummary(
                        checked=False,
                        status="unavailable",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                data = resp.json()
                if not isinstance(data, dict):
                    return ThreatIntelSummary(
                        checked=False,
                        status="unavailable",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                threat = data.get("threat")
                if isinstance(threat, dict) and threat.get("threatTypes"):
                    types = ", ".join(str(t) for t in threat["threatTypes"])
                    return ThreatIntelSummary(
                        checked=True,
                        status="completed",
                        matches=1,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(f"Google Web Risk confirmed threat: {types}",),
                        is_synthetic=False,
                        cache_hit=False,
                        checked_at=now,
                        freshness_seconds=0,
                    )
                return ThreatIntelSummary(
                    checked=True,
                    status="completed",
                    matches=0,
                    provider_ids=(self.provider_id,),
                    matched_reasons=(),
                    is_synthetic=False,
                    cache_hit=False,
                    checked_at=now,
                    freshness_seconds=0,
                )
            except (httpx.TimeoutException, httpx.HTTPError, ValueError) as exc:
                last_exc = exc

        logger.warning(
            "Google Web Risk lookup failed (%s)",
            type(last_exc).__name__ if last_exc else "UnknownError",
        )
        return ThreatIntelSummary(
            checked=False,
            status="unavailable",
            matches=0,
            provider_ids=(self.provider_id,),
            matched_reasons=(),
            is_synthetic=False,
            checked_at=now,
        )


class UrlhausProvider(ScamThreatIntelProvider):
    """abuse.ch URLhaus Community API (POST /v1/url/) using Auth-Key header and form data."""

    provider_id = "urlhaus_community"
    is_synthetic = False

    def __init__(
        self,
        *,
        auth_key: str,
        endpoint_url: str = "https://urlhaus-api.abuse.ch/v1/url/",
        timeout_seconds: float = 3.0,
        max_retries: int = 1,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.auth_key = auth_key.strip()
        self.endpoint_url = endpoint_url.strip()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.transport = transport

    def lookup(
        self, *, ascii_host: str, url_fingerprint: str, canonical_url: str | None = None
    ) -> ThreatIntelSummary:
        _ = url_fingerprint[:16]
        now = datetime.now(UTC)
        if not self.auth_key or not self.endpoint_url:
            return ThreatIntelSummary(
                checked=False,
                status="unavailable",
                matches=0,
                provider_ids=(self.provider_id,),
                matched_reasons=(),
                is_synthetic=False,
                checked_at=now,
            )

        validate_outbound_endpoint(
            self.endpoint_url,
            allowed_hosts=frozenset({"urlhaus-api.abuse.ch"}),
        )
        target_uri = canonical_url or f"https://{ascii_host}/"
        headers = {
            "Auth-Key": self.auth_key,
            "Accept": "application/json",
        }

        last_exc: Exception | None = None
        for _ in range(self.max_retries + 1):
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds,
                    follow_redirects=False,
                    transport=self.transport,
                ) as client:
                    resp = client.post(
                        self.endpoint_url,
                        data={"url": target_uri},
                        headers=headers,
                    )
                if resp.status_code in {401, 403}:
                    logger.warning("URLhaus authentication failed status=%s", resp.status_code)
                    return ThreatIntelSummary(
                        checked=False,
                        status="unavailable",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                if resp.status_code == 429:
                    logger.warning("URLhaus rate limit hit (HTTP 429)")
                    return ThreatIntelSummary(
                        checked=False,
                        status="degraded",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                if resp.status_code >= 400:
                    logger.warning("URLhaus lookup error status=%s", resp.status_code)
                    return ThreatIntelSummary(
                        checked=False,
                        status="unavailable",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                data = resp.json()
                if not isinstance(data, dict) or "query_status" not in data:
                    return ThreatIntelSummary(
                        checked=False,
                        status="unavailable",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        checked_at=now,
                    )
                q_status = str(data.get("query_status") or "").lower()
                if q_status == "ok":
                    threat = str(data.get("threat") or "malware_download")
                    url_status = str(data.get("url_status") or "unknown")
                    return ThreatIntelSummary(
                        checked=True,
                        status="completed",
                        matches=1,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(
                            f"URLhaus confirmed malware URL (threat={threat}, status={url_status}).",
                        ),
                        is_synthetic=False,
                        cache_hit=False,
                        checked_at=now,
                        freshness_seconds=0,
                    )
                if q_status == "no_results":
                    return ThreatIntelSummary(
                        checked=True,
                        status="completed",
                        matches=0,
                        provider_ids=(self.provider_id,),
                        matched_reasons=(),
                        is_synthetic=False,
                        cache_hit=False,
                        checked_at=now,
                        freshness_seconds=0,
                    )
                return ThreatIntelSummary(
                    checked=False,
                    status="unavailable",
                    matches=0,
                    provider_ids=(self.provider_id,),
                    matched_reasons=(),
                    is_synthetic=False,
                    checked_at=now,
                )
            except (httpx.TimeoutException, httpx.HTTPError, ValueError) as exc:
                last_exc = exc

        logger.warning(
            "URLhaus lookup failed (%s)",
            type(last_exc).__name__ if last_exc else "UnknownError",
        )
        return ThreatIntelSummary(
            checked=False,
            status="unavailable",
            matches=0,
            provider_ids=(self.provider_id,),
            matched_reasons=(),
            is_synthetic=False,
            checked_at=now,
        )


class _ThreatIntelCacheAndLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cache: dict[tuple[str, str], tuple[ThreatIntelSummary, float]] = {}
        self._calls: deque[float] = deque()

    def get_cached(self, key: tuple[str, str], ttl_seconds: int) -> ThreatIntelSummary | None:
        if ttl_seconds <= 0:
            return None
        now_mono = time.monotonic()
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            summary, stored_mono = entry
            age = now_mono - stored_mono
            if age > ttl_seconds:
                self._cache.pop(key, None)
                return None
            return replace(summary, cache_hit=True, freshness_seconds=int(age))

    def set_cached(self, key: tuple[str, str], summary: ThreatIntelSummary) -> None:
        with self._lock:
            self._cache[key] = (summary, time.monotonic())

    def allow_call(self, max_per_min: int) -> bool:
        now_mono = time.monotonic()
        cutoff = now_mono - 60.0
        with self._lock:
            while self._calls and self._calls[0] <= cutoff:
                self._calls.popleft()
            if len(self._calls) >= max_per_min:
                return False
            self._calls.append(now_mono)
            return True

    def reset(self) -> None:
        with self._lock:
            self._cache.clear()
            self._calls.clear()


_provider_cache = _ThreatIntelCacheAndLimiter()


def reset_threat_intel_cache() -> None:
    """Clear in-memory threat-intel cache and rate-limit counters (for tests)."""
    _provider_cache.reset()


def check_url_threat_intel(
    *,
    ascii_host: str,
    url_fingerprint: str,
    canonical_url: str | None = None,
    include_threat_intel: bool = True,
    external_endpoint: str | None = None,
    provider_override: ScamThreatIntelProvider | None = None,
    cache_ttl_seconds: int | None = None,
    rate_limit_per_min: int | None = None,
) -> ThreatIntelSummary:
    """Query configured threat-intel provider with TTL cache, rate limit, and SSRF protection."""
    settings = get_settings()
    if (
        not include_threat_intel
        or not ascii_host
        or not settings.scam_threat_intel_enabled
        or (settings.scam_threat_intel_provider == "disabled" and provider_override is None)
    ):
        return ThreatIntelSummary(
            checked=False,
            status="skipped",
            matches=0,
            provider_ids=(),
            matched_reasons=(),
        )

    # Explicit endpoint validation (SSRF / DNS rebinding check)
    if external_endpoint:
        validate_outbound_endpoint(
            external_endpoint,
            allowed_hosts=settings.scam_threat_intel_allowed_host_set,
        )

    if provider_override is not None:
        provider = provider_override
    elif settings.urlhaus_enabled and settings.env != "test":
        provider = UrlhausProvider(
            auth_key=settings.urlhaus_auth_key.get_secret_value(),
            endpoint_url=settings.urlhaus_endpoint,
            timeout_seconds=settings.urlhaus_timeout_seconds,
            max_retries=settings.scam_threat_intel_max_retries,
        )
    elif settings.web_risk_enabled and settings.env != "test":
        provider = GoogleWebRiskProvider(
            api_key=settings.web_risk_api_key.get_secret_value(),
            endpoint_url=settings.web_risk_endpoint,
            timeout_seconds=settings.web_risk_timeout_seconds,
            max_retries=settings.scam_threat_intel_max_retries,
        )
    elif settings.scam_threat_intel_provider == "http":
        provider = HttpThreatIntelProvider(
            endpoint_url=settings.scam_threat_intel_endpoint,
            allowed_hosts=settings.scam_threat_intel_allowed_host_set,
            api_key=settings.scam_threat_intel_api_key.get_secret_value(),
            timeout_seconds=settings.scam_threat_intel_timeout_seconds,
            max_retries=settings.scam_threat_intel_max_retries,
        )
    else:
        provider = SyntheticMockThreatIntelProvider()

    ttl = (
        cache_ttl_seconds
        if cache_ttl_seconds is not None
        else settings.scam_threat_intel_cache_ttl_seconds
    )
    cache_key = (provider.provider_id, url_fingerprint)
    cached = _provider_cache.get_cached(cache_key, ttl)
    if cached is not None:
        return cached

    rpm = (
        rate_limit_per_min
        if rate_limit_per_min is not None
        else settings.scam_threat_intel_rate_limit_per_min
    )
    if not _provider_cache.allow_call(rpm):
        return ThreatIntelSummary(
            checked=False,
            status="degraded",
            matches=0,
            provider_ids=(provider.provider_id,),
            matched_reasons=(),
            is_synthetic=provider.is_synthetic,
            checked_at=datetime.now(UTC),
        )

    result = provider.lookup(
        ascii_host=ascii_host,
        url_fingerprint=url_fingerprint,
        canonical_url=canonical_url,
    )

    if result.status == "completed":
        _provider_cache.set_cached(cache_key, result)
    return result
