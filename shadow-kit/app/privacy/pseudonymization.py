"""Tenant-scoped keyed HMAC-SHA-256 pseudonymisation gate.

Pseudonymisation is not anonymisation; protect SHADOW_HASH_SECRET accordingly.
Never logs secrets or raw identifiers.
"""

from __future__ import annotations

import hashlib
import hmac
import os


class SecretMissingError(RuntimeError):
    """Raised when SHADOW_HASH_SECRET is missing or empty."""

    code = "SHADOW_HASH_SECRET_MISSING"


def derive_tenant_hmac_key(
    *,
    organization_id: str,
    secret: str | None = None,
    key_version: str | None = None,
) -> tuple[bytes, str]:
    """Derive a tenant-scoped HMAC key to prevent cross-bank pseudonym correlation."""
    raw_secret = (secret if secret is not None else os.getenv("SHADOW_HASH_SECRET", "")).strip()
    if not raw_secret or len(raw_secret) < 16:
        raise SecretMissingError(
            "SHADOW_HASH_SECRET (>= 16 chars) is required; failing closed."
        )
    ver = (key_version or os.getenv("SHADOW_HASH_KEY_VERSION", "v1")).strip() or "v1"
    org = organization_id.strip() or "default_org"
    derived = hmac.new(
        raw_secret.encode("utf-8"),
        f"artha-shadow:{org}:{ver}".encode(),
        hashlib.sha256,
    ).digest()
    return derived, ver


def hmac_pseudonymize(
    raw_identifier: str,
    *,
    organization_id: str,
    namespace: str,
    secret: str | None = None,
    key_version: str | None = None,
) -> str:
    """Compute a deterministic, tenant-scoped keyed HMAC-SHA-256 pseudonym."""
    cleaned = raw_identifier.strip()
    if not cleaned:
        raise ValueError(f"Identifier in namespace '{namespace}' cannot be empty.")
    key, ver = derive_tenant_hmac_key(
        organization_id=organization_id,
        secret=secret,
        key_version=key_version,
    )
    mac = hmac.new(
        key,
        f"{namespace}:{cleaned}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{ver}_{mac[:32]}"
