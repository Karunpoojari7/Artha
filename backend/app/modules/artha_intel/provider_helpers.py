"""Basic indicator validation and masking helpers for ARTHA INTEL providers."""

from __future__ import annotations

import ipaddress
import re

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
