"""Provider-independent infrastructure intelligence interface and SSRF-safe synthetic adapter."""

from __future__ import annotations

import ipaddress
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar

from fastapi import status

from app.core.errors import ArthaError

_DOMAIN_RE = re.compile(r"^(?=.{3,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_BLOCKED_SCHEMES = ("http://", "https://", "file://", "ftp://", "gopher://", "javascript:", "data:")
_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".arpa", ".home")


def validate_safe_indicator_value(indicator_type: str, raw_value: str) -> str:
    """Validate and normalize indicator values while blocking SSRF, private networks, and unsafe URLs."""
    val = raw_value.strip()
    if not val or len(val) > 256:
        raise ArthaError(
            code="INVALID_INDICATOR_VALUE",
            message="Indicator value must be between 1 and 256 characters.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    lower = val.lower()
    if any(lower.startswith(scheme) for scheme in _BLOCKED_SCHEMES) or "://" in lower:
        raise ArthaError(
            code="UNSAFE_INDICATOR_URL_BLOCKED",
            message="URLs and network schemes are rejected; submit canonical domain or IP indicators only.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    if indicator_type == "ip_address":
        try:
            ip = ipaddress.ip_address(val)
        except ValueError as exc:
            raise ArthaError(
                code="INVALID_IP_INDICATOR",
                message="Invalid IP address format.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            ) from exc
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise ArthaError(
                code="PRIVATE_IP_BLOCKED",
                message="Private, loopback, link-local, or reserved IP addresses are not permitted.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return str(ip)

    if indicator_type == "domain":
        if (
            lower in {"localhost", "localhost.localdomain"}
            or any(lower.endswith(s) for s in _BLOCKED_HOST_SUFFIXES)
            or "/" in lower
            or ":" in lower
            or not _DOMAIN_RE.match(lower)
        ):
            raise ArthaError(
                code="INVALID_OR_UNSAFE_DOMAIN",
                message="Domain must be a valid public-format hostname without scheme, port, or path.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return lower

    return val


def mask_sensitive_indicator(indicator_type: str, value: str) -> str:
    """Protect sensitive identifiers in display surfaces without losing investigative utility."""
    if indicator_type == "bank_account":
        return f"****{value[-4:]}" if len(value) > 4 else "****"
    if indicator_type == "phone":
        return f"{value[:3]}****{value[-2:]}" if len(value) > 5 else "****"
    return value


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


class IntelProviderAdapter(ABC):
    """Provider-independent interface for domain/IP/hosting intelligence."""

    @abstractmethod
    def lookup(self, indicator_type: str, indicator_value: str) -> InfraLookupResult:
        """Query deterministic or approved provider for contextual infrastructure metadata."""


class SyntheticInfrastructureIntelProvider(IntelProviderAdapter):
    """Deterministic synthetic infrastructure intelligence adapter (no outbound network calls)."""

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
            "merchant-portal-demo.example",
        ): {
            "registrar": "SYNTHETIC-REGISTRAR-GLOBAL",
            "created_days_ago": 740,
            "resolved_ip": "203.0.113.15",
            "asn": "AS64520",
            "hosting_provider": "Synthetic Enterprise CDN",
            "tls_issuer": "Synthetic Enterprise CA",
            "confidence_level": "low",
            "summary": "Established synthetic merchant domain on multi-tenant CDN.",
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
        fixture = self._FIXTURES.get((indicator_type, safe_val))
        if fixture is None:
            return InfraLookupResult(
                provider_name="synthetic_infra_v1",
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
            )
        return InfraLookupResult(
            provider_name="synthetic_infra_v1",
            indicator_type=indicator_type,
            indicator_value=safe_val,
            source_type="synthetic_imported",
            epistemic_class="derived_indicator",
            confidence_level=str(fixture["confidence_level"]),
            summary=str(fixture["summary"]),
            attributes={k: v for k, v in fixture.items() if k not in {"summary", "confidence_level"}},
            caveat=(
                "Synthetic fixture intelligence only; shared hosting or IP resolution does not "
                "prove common control or criminal activity."
            ),
        )
