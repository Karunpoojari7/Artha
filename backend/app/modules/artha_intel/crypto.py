"""Keyed HMAC fingerprinting and AES-256-GCM protection for sensitive ARTHA INTEL identifiers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SENSITIVE_INDICATOR_TYPES = frozenset({"bank_account", "phone", "device"})
AEAD_PREFIX = "AEAD1:"
_DEV_HMAC_SEED = b"artha-local-dev-intel-hmac-key-not-for-prod"
_DEV_AEAD_SEED = b"artha-local-dev-intel-aead-key-not-for-prod"


@dataclass(frozen=True)
class IntelKeyring:
    active_hmac_kid: str
    hmac_keys: dict[str, bytes]
    active_aead_kid: str
    aead_keys: dict[str, bytes]


def _derive_dev_key(seed: bytes, purpose: str) -> bytes:
    return hashlib.sha256(seed + purpose.encode("utf-8")).digest()


def _parse_key_map(raw_json: str | None) -> dict[str, bytes]:
    if not raw_json:
        return {}
    parsed = json.loads(raw_json)
    if not isinstance(parsed, dict):
        raise TypeError("Key map must be a JSON object mapping key_id -> base64/hex key.")
    out: dict[str, bytes] = {}
    for kid, secret_b64 in parsed.items():
        raw = base64.b64decode(str(secret_b64))
        if len(raw) != 32:
            raise ValueError(f"Key '{kid}' must decode to 32 bytes.")
        out[str(kid)] = raw
    return out


def get_intel_keyring() -> IntelKeyring:
    """Load HMAC & AEAD keys from environment; forbid dev fallbacks in staging/production."""
    env = os.getenv("ARTHA_ENV", "development").lower()
    hmac_map = _parse_key_map(os.getenv("ARTHA_INTEL_HMAC_KEYS"))
    aead_map = _parse_key_map(os.getenv("ARTHA_INTEL_AEAD_KEYS"))
    active_hmac_kid = os.getenv("ARTHA_INTEL_HMAC_ACTIVE_KEY_ID", "ihmac-v1")
    active_aead_kid = os.getenv("ARTHA_INTEL_AEAD_ACTIVE_KEY_ID", "iaead-v1")

    if not hmac_map:
        if env in {"staging", "production"}:
            raise RuntimeError("ARTHA_INTEL_HMAC_KEYS must be configured in staging/production.")
        hmac_map = {active_hmac_kid: _derive_dev_key(_DEV_HMAC_SEED, active_hmac_kid)}

    if not aead_map:
        if env in {"staging", "production"}:
            raise RuntimeError("ARTHA_INTEL_AEAD_KEYS must be configured in staging/production.")
        aead_map = {active_aead_kid: _derive_dev_key(_DEV_AEAD_SEED, active_aead_kid)}

    if active_hmac_kid not in hmac_map:
        active_hmac_kid = next(iter(hmac_map))
    if active_aead_kid not in aead_map:
        active_aead_kid = next(iter(aead_map))

    return IntelKeyring(
        active_hmac_kid=active_hmac_kid,
        hmac_keys=hmac_map,
        active_aead_kid=active_aead_kid,
        aead_keys=aead_map,
    )


def legacy_sha256_fingerprint(indicator_type: str, normalized_value: str) -> str:
    """Legacy Milestone 14 plain SHA-256 fingerprint retained for read-time compatibility."""
    return hashlib.sha256(f"{indicator_type}:{normalized_value.lower()}".encode()).hexdigest()


def compute_keyed_fingerprint(
    indicator_type: str,
    normalized_value: str,
    *,
    keyring: IntelKeyring | None = None,
    key_id: str | None = None,
) -> str:
    """Compute deterministic keyed HMAC-SHA256 fingerprint (64-char hex)."""
    kr = keyring or get_intel_keyring()
    kid = key_id or kr.active_hmac_kid
    key = kr.hmac_keys[kid]
    msg = f"{indicator_type}:{normalized_value.lower()}".encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def all_candidate_fingerprints(
    indicator_type: str,
    normalized_value: str,
    *,
    keyring: IntelKeyring | None = None,
) -> list[str]:
    """Return all valid fingerprints (all configured HMAC keys + legacy SHA-256) for rotation-safe lookup."""
    kr = keyring or get_intel_keyring()
    candidates = [
        compute_keyed_fingerprint(indicator_type, normalized_value, keyring=kr, key_id=kid)
        for kid in kr.hmac_keys
    ]
    candidates.append(legacy_sha256_fingerprint(indicator_type, normalized_value))
    return list(dict.fromkeys(candidates))


def encrypt_sensitive_indicator_value(
    indicator_type: str,
    plaintext: str,
    *,
    aad: str,
    keyring: IntelKeyring | None = None,
) -> str:
    """Encrypt sensitive indicator values at rest using AES-256-GCM; non-sensitive types remain canonical."""
    if indicator_type not in SENSITIVE_INDICATOR_TYPES:
        return plaintext
    kr = keyring or get_intel_keyring()
    kid = kr.active_aead_kid
    key = kr.aead_keys[kid]
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), aad.encode("utf-8"))
    payload = base64.urlsafe_b64encode(nonce + ct).decode("ascii")
    return f"{AEAD_PREFIX}{kid}:{payload}"


def decrypt_sensitive_indicator_value(
    stored_value: str,
    *,
    aad: str,
    keyring: IntelKeyring | None = None,
) -> str:
    """Decrypt AES-256-GCM indicator value; passes through legacy plaintext records."""
    if not stored_value.startswith(AEAD_PREFIX):
        return stored_value
    body = stored_value[len(AEAD_PREFIX) :]
    kid, b64_blob = body.split(":", 1)
    kr = keyring or get_intel_keyring()
    if kid not in kr.aead_keys:
        raise ValueError(f"Unknown AEAD key id '{kid}'.")
    raw = base64.urlsafe_b64decode(b64_blob.encode("ascii"))
    nonce, ct = raw[:12], raw[12:]
    try:
        pt = AESGCM(kr.aead_keys[kid]).decrypt(nonce, ct, aad.encode("utf-8"))
    except InvalidTag as exc:
        raise ValueError("Indicator ciphertext authentication failed.") from exc
    return pt.decode("utf-8")


def rekey_sensitive_indicator_value(
    stored_value: str,
    *,
    indicator_type: str,
    aad: str,
    keyring: IntelKeyring | None = None,
) -> str:
    """Decrypt under prior key (or legacy plaintext) and re-encrypt under the active AEAD key."""
    kr = keyring or get_intel_keyring()
    plaintext = decrypt_sensitive_indicator_value(stored_value, aad=aad, keyring=kr)
    return encrypt_sensitive_indicator_value(indicator_type, plaintext, aad=aad, keyring=kr)
