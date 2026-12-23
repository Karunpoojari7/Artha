"""Provider-independent external intelligence interface, SSRF/DNS guards, and synthetic providers."""

from __future__ import annotations

import ipaddress
import os
import socket
import time
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import ClassVar
from urllib.parse import urlparse

from fastapi import status

from app.core.errors import ArthaError
from app.modules.artha_intel.provider_helpers import (  # noqa: F401
    mask_sensitive_indicator,
    validate_safe_indicator_value,
)

ResolverFn = Callable[[str, int], list[tuple[object, ...]]]


def _is_disallowed_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_outbound_endpoint(
    endpoint_url: str,
    *,
    allowed_hosts: frozenset[str],
    resolver: ResolverFn | None = None,
) -> str:
    """Enforce HTTPS, allowlisted hostnames, and DNS resolution free of private/reserved IPs."""
    parsed = urlparse(endpoint_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ArthaError(
            code="UNSAFE_PROVIDER_ENDPOINT",
            message="Provider endpoint must use HTTPS with an allowlisted hostname.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    host = parsed.hostname.lower()
    if host not in allowed_hosts:
        raise ArthaError(
            code="PROVIDER_HOST_NOT_ALLOWLISTED",
            message=f"Provider host '{host}' is not in the explicit allowlist.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    resolve_fn = resolver or (lambda h, p: socket.getaddrinfo(h, p, type=socket.SOCK_STREAM))
    try:
        addr_infos = resolve_fn(host, parsed.port or 443)
    except OSError as exc:
        raise ArthaError(
            code="PROVIDER_DNS_RESOLUTION_FAILED",
            message="Provider DNS resolution failed safely.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc

    resolved_ips: list[str] = []
    for info in addr_infos:
        sockaddr = info[4]
        if isinstance(sockaddr, tuple) and sockaddr:
            ip_str = str(sockaddr[0])
            if _is_disallowed_ip(ip_str):
                raise ArthaError(
                    code="PROVIDER_DNS_REBINDING_BLOCKED",
                    message="Provider resolved to a private, loopback, or reserved IP address.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            resolved_ips.append(ip_str)

    if not resolved_ips:
        raise ArthaError(
            code="PROVIDER_DNS_EMPTY",
            message="Provider DNS resolution returned no valid public IP addresses.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return endpoint_url


@dataclass(frozen=True)
class ProviderConfig:
    provider_id: str
    display_name: str
    capabilities: tuple[str, ...]
    source_reliability: str  # A_reliable | B_usually_reliable | C_fairly_reliable | D_not_usually_reliable
    endpoint_url: str
    allowed_host: str
    auth_env_var: str
    require_auth: bool = False
    timeout_seconds: float = 3.0
    max_response_bytes: int = 65_536
    rate_limit_per_min: int = 60
    max_retries: int = 1
    is_synthetic: bool = True


@dataclass
class ProviderHealthState:
    status: str = "healthy"  # healthy | degraded | unavailable
    consecutive_failures: int = 0
    total_requests: int = 0
    last_error: str | None = None
    last_checked_at: datetime | None = None
    recent_calls: deque[float] = field(default_factory=deque)


class ProtectedProviderTransport:
    """Enforces allowlisting, DNS/SSRF safety, timeouts, size caps, rate limits, and secret hygiene."""

    def __init__(self, resolver: ResolverFn | None = None) -> None:
        self._resolver = resolver
        self._health: dict[str, ProviderHealthState] = {}

    def get_health(self, provider_id: str) -> ProviderHealthState:
        return self._health.setdefault(provider_id, ProviderHealthState())

    def _check_rate_limit(self, cfg: ProviderConfig, health: ProviderHealthState) -> None:
        now = time.monotonic()
        while health.recent_calls and now - health.recent_calls[0] > 60.0:
            health.recent_calls.popleft()
        if len(health.recent_calls) >= cfg.rate_limit_per_min:
            raise ArthaError(
                code="PROVIDER_RATE_LIMITED",
                message=f"Rate limit exceeded for provider '{cfg.provider_id}'.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        health.recent_calls.append(now)

    def _load_credential(self, cfg: ProviderConfig) -> str | None:
        token = os.getenv(cfg.auth_env_var)
        if cfg.require_auth and not token:
            raise ArthaError(
                code="PROVIDER_AUTH_MISSING",
                message=f"Protected credential for provider '{cfg.provider_id}' is not configured.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return token

    def execute(
        self,
        cfg: ProviderConfig,
        call_fn: Callable[[dict[str, str]], tuple[int, bytes]],
    ) -> bytes:
        health = self.get_health(cfg.provider_id)
        health.total_requests += 1
        health.last_checked_at = datetime.now(UTC)

        self._check_rate_limit(cfg, health)
        validate_outbound_endpoint(
            cfg.endpoint_url,
            allowed_hosts=frozenset({cfg.allowed_host}),
            resolver=self._resolver,
        )
        token = self._load_credential(cfg)
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        attempts = 0
        last_exc: ArthaError | None = None
        while attempts <= cfg.max_retries:
            attempts += 1
            try:
                status_code, body = call_fn(headers)
                if 300 <= status_code < 400:
                    raise ArthaError(
                        code="PROVIDER_REDIRECT_BLOCKED",
                        message="Provider HTTP redirects are blocked for SSRF safety.",
                        status_code=status.HTTP_502_BAD_GATEWAY,
                    )
                if status_code >= 500 or status_code == 401 or status_code == 403:
                    raise ArthaError(
                        code="PROVIDER_UPSTREAM_ERROR",
                        message=f"Provider '{cfg.provider_id}' returned upstream status {status_code}.",
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    )
                if len(body) > cfg.max_response_bytes:
                    raise ArthaError(
                        code="PROVIDER_RESPONSE_TOO_LARGE",
                        message=f"Provider '{cfg.provider_id}' response exceeded {cfg.max_response_bytes} bytes.",
                        status_code=status.HTTP_502_BAD_GATEWAY,
                    )
                health.consecutive_failures = 0
                health.status = "healthy"
                health.last_error = None
                return body
            except TimeoutError as exc:
                last_exc = ArthaError(
                    code="PROVIDER_TIMEOUT",
                    message=f"Provider '{cfg.provider_id}' timed out after {cfg.timeout_seconds}s.",
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                )
                last_exc.__cause__ = exc
            except ArthaError as exc:
                last_exc = exc
                if exc.code in {"PROVIDER_REDIRECT_BLOCKED", "PROVIDER_RESPONSE_TOO_LARGE"}:
                    break

        health.consecutive_failures += 1
        health.status = "unavailable" if health.consecutive_failures >= 2 else "degraded"
        health.last_error = last_exc.code if last_exc else "PROVIDER_ERROR"
        assert last_exc is not None
        raise last_exc


@dataclass(frozen=True)
class InfraLookupResult:
    provider_name: str
    indicator_type: str
    indicator_value: str
    source_type: str
    epistemic_class: str
    confidence_level: str
    summary: str
    attributes: dict[str, object]
    caveat: str
    source_reliability: str = "B_usually_reliable"
    provider_ref: str = "synth-ref-0"
    collected_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    observed_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None
    is_stale: bool = False


class IntelProviderAdapter(ABC):
    """Provider-independent interface for domain/IP/hosting/threat/fraud intelligence."""

    config: ProviderConfig

    @abstractmethod
    def lookup(self, indicator_type: str, indicator_value: str) -> InfraLookupResult:
        """Query deterministic or approved provider for contextual intelligence metadata."""


class SyntheticInfrastructureIntelProvider(IntelProviderAdapter):
    """Deterministic synthetic infrastructure intelligence adapter (no outbound network calls)."""

    config: ClassVar[ProviderConfig] = ProviderConfig(
        provider_id="synthetic_infra_v1",
        display_name="Synthetic Infrastructure & ASN Provider",
        capabilities=("ip_reputation", "domain_reputation", "hosting_asn"),
        source_reliability="B_usually_reliable",
        endpoint_url="https://infra.synthetic.artha.local/v1/lookup",
        allowed_host="infra.synthetic.artha.local",
        auth_env_var="ARTHA_SYNTH_INFRA_TOKEN",
    )

    _FIXTURES: ClassVar[dict[tuple[str, str], dict[str, object]]] = {
        (
            "domain",
            "pay-verify-synth.example",
        ): {
            "registrar": "SYNTHETIC-REGISTRAR-IN",
            "created_days_ago": 9,
            "resolved_ip": "198.51.100.42",
            "asn": "AS64512",
            "hosting_provider": "Synthetic Cloud Hosting Ltd",
            "tls_issuer": "Synthetic CA",
            "confidence_level": "medium",
            "summary": "Synthetic recently registered payment-themed domain resolving to 198.51.100.42 (AS64512).",
        },
        (
            "ip_address",
            "198.51.100.42",
        ): {
            "asn": "AS64512",
            "hosting_provider": "Synthetic Cloud Hosting Ltd",
            "country": "IN",
            "shared_hosting_note": "Multi-tenant synthetic VPS block.",
            "confidence_level": "medium",
            "summary": "Synthetic cloud hosting IP (AS64512). Shared hosting does not establish common ownership.",
        },
        (
            "domain",
            "conflict-domain.example",
        ): {
            "registrar": "SYNTHETIC-REGISTRAR-GLOBAL",
            "created_days_ago": 420,
            "resolved_ip": "203.0.113.88",
            "asn": "AS64525",
            "confidence_level": "low",
            "summary": "Benign established synthetic domain profile in infrastructure DNS registry.",
        },
        (
            "domain",
            "stale-domain.example",
        ): {
            "registrar": "SYNTHETIC-REGISTRAR-IN",
            "created_days_ago": 180,
            "resolved_ip": "203.0.113.99",
            "confidence_level": "medium",
            "expired_days_ago": 10,
            "summary": "Historical synthetic infrastructure snapshot (expired TTL).",
        },
    }

    def lookup(self, indicator_type: str, indicator_value: str) -> InfraLookupResult:
        safe_val = validate_safe_indicator_value(indicator_type, indicator_value)
        if safe_val == "fail-provider.example":
            raise ArthaError(
                code="INTEL_PROVIDER_UNAVAILABLE",
                message="Synthetic intelligence provider simulated failure for resilience testing.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        now = datetime.now(UTC)
        fixture = self._FIXTURES.get((indicator_type, safe_val))
        if fixture is None:
            return InfraLookupResult(
                provider_name=self.config.provider_id,
                indicator_type=indicator_type,
                indicator_value=safe_val,
                source_type="synthetic_imported",
                epistemic_class="unverified_intel",
                confidence_level="low",
                summary=f"No synthetic threat fixture recorded for {indicator_type} '{safe_val}'.",
                attributes={"matched_fixture": False},
                caveat=(
                    "Contextual infrastructure metadata only; shared hosting, IP, or domain "
                    "association does not prove common ownership or criminal activity."
                ),
                source_reliability=self.config.source_reliability,
                provider_ref=f"{self.config.provider_id}:{indicator_type}:{safe_val}",
                collected_at=now,
                observed_at=now,
                expires_at=now + timedelta(days=30),
            )
        exp_days = int(fixture.get("expired_days_ago", 0))
        expires_at = now - timedelta(days=exp_days) if exp_days > 0 else now + timedelta(days=30)
        return InfraLookupResult(
            provider_name=self.config.provider_id,
            indicator_type=indicator_type,
            indicator_value=safe_val,
            source_type="synthetic_imported",
            epistemic_class="derived_indicator",
            confidence_level=str(fixture["confidence_level"]),
            summary=str(fixture["summary"]),
            attributes={
                k: v for k, v in fixture.items() if k not in {"summary", "confidence_level", "expired_days_ago"}
            },
            caveat=(
                "Synthetic fixture intelligence only; shared hosting or IP resolution does not "
                "prove common control or criminal activity."
            ),
            source_reliability=self.config.source_reliability,
            provider_ref=f"{self.config.provider_id}:{indicator_type}:{safe_val}",
            collected_at=now,
            observed_at=now - timedelta(days=exp_days),
            expires_at=expires_at,
            is_stale=exp_days > 0,
        )


class SyntheticThreatFeedProvider(IntelProviderAdapter):
    """Deterministic synthetic threat-indicator feed adapter."""

    config: ClassVar[ProviderConfig] = ProviderConfig(
        provider_id="synthetic_threat_feed_v1",
        display_name="Synthetic Cyber Threat Feed",
        capabilities=("threat_feed", "domain_reputation", "ip_reputation"),
        source_reliability="A_reliable",
        endpoint_url="https://threatfeed.synthetic.artha.local/v1/query",
        allowed_host="threatfeed.synthetic.artha.local",
        auth_env_var="ARTHA_SYNTH_THREAT_TOKEN",
    )

    _FIXTURES: ClassVar[dict[tuple[str, str], dict[str, object]]] = {
        (
            "domain",
            "pay-verify-synth.example",
        ): {
            "feed_category": "synthetic_phishing_lure",
            "confidence_level": "high",
            "summary": "Synthetic threat feed lists domain in simulated phishing-lure fixture.",
        },
        (
            "domain",
            "conflict-domain.example",
        ): {
            "feed_category": "synthetic_unverified_report",
            "confidence_level": "high",
            "summary": "Synthetic threat feed lists domain as high-concern lure (conflicts with infra provider).",
        },
    }

    def lookup(self, indicator_type: str, indicator_value: str) -> InfraLookupResult:
        safe_val = validate_safe_indicator_value(indicator_type, indicator_value)
        now = datetime.now(UTC)
        fixture = self._FIXTURES.get((indicator_type, safe_val))
        if fixture is None:
            return InfraLookupResult(
                provider_name=self.config.provider_id,
                indicator_type=indicator_type,
                indicator_value=safe_val,
                source_type="synthetic_imported",
                epistemic_class="unverified_intel",
                confidence_level="low",
                summary=f"No synthetic threat feed match for '{safe_val}'.",
                attributes={"matched_fixture": False},
                caveat="Synthetic threat feed fixture only; never auto-confirms criminal activity.",
                source_reliability=self.config.source_reliability,
                provider_ref=f"{self.config.provider_id}:{indicator_type}:{safe_val}",
                collected_at=now,
                observed_at=now,
                expires_at=now + timedelta(days=14),
            )
        return InfraLookupResult(
            provider_name=self.config.provider_id,
            indicator_type=indicator_type,
            indicator_value=safe_val,
            source_type="synthetic_imported",
            epistemic_class="unverified_intel",
            confidence_level=str(fixture["confidence_level"]),
            summary=str(fixture["summary"]),
            attributes={"feed_category": fixture["feed_category"]},
            caveat="Synthetic threat feed fixture; requires analyst review before verification.",
            source_reliability=self.config.source_reliability,
            provider_ref=f"{self.config.provider_id}:{indicator_type}:{safe_val}",
            collected_at=now,
            observed_at=now,
            expires_at=now + timedelta(days=14),
        )


class SyntheticFraudIntelProvider(IntelProviderAdapter):
    """Deterministic synthetic financial-fraud intelligence adapter."""

    config: ClassVar[ProviderConfig] = ProviderConfig(
        provider_id="synthetic_fraud_intel_v1",
        display_name="Synthetic Financial Fraud Intelligence",
        capabilities=("fraud_intel",),
        source_reliability="C_fairly_reliable",
        endpoint_url="https://fraudintel.synthetic.artha.local/v1/check",
        allowed_host="fraudintel.synthetic.artha.local",
        auth_env_var="ARTHA_SYNTH_FRAUD_TOKEN",
    )

    _FIXTURES: ClassVar[dict[tuple[str, str], dict[str, object]]] = {
        (
            "counterparty",
            "suspect_domain_cp@upi",
        ): {
            "report_count": 3,
            "confidence_level": "medium",
            "summary": "Synthetic consortium reports 3 unverified mule-scam leads referencing this handle.",
        },
    }

    def lookup(self, indicator_type: str, indicator_value: str) -> InfraLookupResult:
        safe_val = validate_safe_indicator_value(indicator_type, indicator_value)
        now = datetime.now(UTC)
        fixture = self._FIXTURES.get((indicator_type, safe_val))
        if fixture is None:
            return InfraLookupResult(
                provider_name=self.config.provider_id,
                indicator_type=indicator_type,
                indicator_value=safe_val,
                source_type="synthetic_imported",
                epistemic_class="unverified_intel",
                confidence_level="low",
                summary=f"No synthetic fraud-intelligence record for '{safe_val}'.",
                attributes={"matched_fixture": False},
                caveat="Synthetic fraud intel fixture only; not a legal determination.",
                source_reliability=self.config.source_reliability,
                provider_ref=f"{self.config.provider_id}:{indicator_type}:{safe_val}",
                collected_at=now,
                observed_at=now,
                expires_at=now + timedelta(days=7),
            )
        return InfraLookupResult(
            provider_name=self.config.provider_id,
            indicator_type=indicator_type,
            indicator_value=safe_val,
            source_type="synthetic_imported",
            epistemic_class="unverified_intel",
            confidence_level=str(fixture["confidence_level"]),
            summary=str(fixture["summary"]),
            attributes={"report_count": fixture["report_count"]},
            caveat="Unverified synthetic consortium lead; requires corroborating evidence.",
            source_reliability=self.config.source_reliability,
            provider_ref=f"{self.config.provider_id}:{indicator_type}:{safe_val}",
            collected_at=now,
            observed_at=now,
            expires_at=now + timedelta(days=7),
        )


PROVIDER_REGISTRY: dict[str, IntelProviderAdapter] = {
    "synthetic_infra_v1": SyntheticInfrastructureIntelProvider(),
    "synthetic_threat_feed_v1": SyntheticThreatFeedProvider(),
    "synthetic_fraud_intel_v1": SyntheticFraudIntelProvider(),
}
