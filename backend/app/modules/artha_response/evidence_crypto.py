"""AEAD (AES-256-GCM) envelope encryption and key-ring management for ARTHA Evidence Vault."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import struct
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ENVELOPE_MAGIC = b"ARTHAENC1"
_DEV_FALLBACK_SEED = "artha-local-dev-evidence-kek-not-for-production"


@dataclass(frozen=True)
class EvidenceKeyRing:
    active_key_id: str
    keys: dict[str, bytes]  # key_id -> 32-byte AES-256 KEK


def _derive_32_byte_key(raw: str) -> bytes:
    """Normalize a base64-encoded 32-byte key or passphrase into a 32-byte AES-256 KEK."""
    try:
        decoded = base64.urlsafe_b64decode(raw.encode("ascii"))
        if len(decoded) == 32:
            return decoded
    except (ValueError, binascii.Error, UnicodeEncodeError):
        return hashlib.sha256(raw.encode("utf-8")).digest()
    return hashlib.sha256(raw.encode("utf-8")).digest()


def load_evidence_keyring() -> EvidenceKeyRing:
    """
    Load evidence Key Encryption Keys (KEKs) from environment configuration.
    - Production/Staging: requires ARTHA_EVIDENCE_KEYS_JSON or ARTHA_EVIDENCE_MASTER_KEY.
    - Development/Test: falls back to a deterministic local-only dev KEK if unset.
    """
    env = os.getenv("ARTHA_ENV", "development").lower()
    active_id = os.getenv("ARTHA_EVIDENCE_ACTIVE_KEY_ID", "dev-k1")
    keys_json = os.getenv("ARTHA_EVIDENCE_KEYS_JSON")
    master_key = os.getenv("ARTHA_EVIDENCE_MASTER_KEY")

    keys: dict[str, bytes] = {}
    if keys_json:
        parsed = json.loads(keys_json)
        if not isinstance(parsed, dict) or not parsed:
            raise ValueError("ARTHA_EVIDENCE_KEYS_JSON must be a non-empty JSON object.")
        for kid, raw in parsed.items():
            keys[str(kid)] = _derive_32_byte_key(str(raw))
        if active_id not in keys:
            active_id = next(iter(keys.keys()))
    elif master_key:
        keys[active_id] = _derive_32_byte_key(master_key)
    else:
        if env in {"staging", "production"}:
            raise RuntimeError(
                "ARTHA_EVIDENCE_KEYS_JSON or ARTHA_EVIDENCE_MASTER_KEY must be set in staging/production."
            )
        keys[active_id] = hashlib.sha256(_DEV_FALLBACK_SEED.encode("utf-8")).digest()

    return EvidenceKeyRing(active_key_id=active_id, keys=keys)


def seal_evidence_envelope(
    plaintext: bytes,
    *,
    aad: bytes,
    keyring: EvidenceKeyRing | None = None,
) -> bytes:
    """Encrypt evidence bytes using a fresh random 256-bit DEK wrapped by the active KEK."""
    kr = keyring or load_evidence_keyring()
    kek = kr.keys[kr.active_key_id]
    dek = os.urandom(32)

    wrap_nonce = os.urandom(12)
    wrapped_dek = AESGCM(kek).encrypt(wrap_nonce, dek, kr.active_key_id.encode("utf-8"))

    data_nonce = os.urandom(12)
    ciphertext = AESGCM(dek).encrypt(data_nonce, plaintext, aad)

    kid_bytes = kr.active_key_id.encode("utf-8")
    header = (
        ENVELOPE_MAGIC
        + struct.pack(">B", len(kid_bytes))
        + kid_bytes
        + wrap_nonce
        + struct.pack(">H", len(wrapped_dek))
        + wrapped_dek
        + data_nonce
    )
    return header + ciphertext


def open_evidence_envelope(
    blob: bytes,
    *,
    aad: bytes,
    keyring: EvidenceKeyRing | None = None,
) -> tuple[bool, bytes | None]:
    """Decrypt an ARTHAENC1 envelope. Returns (ok, plaintext) without raising on tampering."""
    if not blob.startswith(ENVELOPE_MAGIC):
        return False, None
    kr = keyring or load_evidence_keyring()
    try:
        offset = len(ENVELOPE_MAGIC)
        kid_len = blob[offset]
        offset += 1
        key_id = blob[offset : offset + kid_len].decode("utf-8")
        offset += kid_len
        wrap_nonce = blob[offset : offset + 12]
        offset += 12
        (wrapped_len,) = struct.unpack(">H", blob[offset : offset + 2])
        offset += 2
        wrapped_dek = blob[offset : offset + wrapped_len]
        offset += wrapped_len
        data_nonce = blob[offset : offset + 12]
        offset += 12
        ciphertext = blob[offset:]

        kek = kr.keys.get(key_id)
        if kek is None:
            return False, None
        dek = AESGCM(kek).decrypt(wrap_nonce, wrapped_dek, key_id.encode("utf-8"))
        plaintext = AESGCM(dek).decrypt(data_nonce, ciphertext, aad)
        return True, plaintext
    except (InvalidTag, ValueError, IndexError, UnicodeDecodeError, struct.error):
        return False, None


def rotate_envelope_kek(
    blob: bytes,
    *,
    keyring: EvidenceKeyRing,
) -> bytes:
    """Re-wrap the DEK inside an ARTHAENC1 envelope to keyring.active_key_id without touching ciphertext."""
    if not blob.startswith(ENVELOPE_MAGIC):
        raise ValueError("Not a valid ARTHAENC1 envelope.")
    offset = len(ENVELOPE_MAGIC)
    kid_len = blob[offset]
    offset += 1
    old_key_id = blob[offset : offset + kid_len].decode("utf-8")
    offset += kid_len
    wrap_nonce = blob[offset : offset + 12]
    offset += 12
    (wrapped_len,) = struct.unpack(">H", blob[offset : offset + 2])
    offset += 2
    wrapped_dek = blob[offset : offset + wrapped_len]
    offset += wrapped_len
    rest = blob[offset:]  # data_nonce + ciphertext

    old_kek = keyring.keys.get(old_key_id)
    if old_kek is None:
        raise ValueError(f"Unknown key_id '{old_key_id}' during rotation.")
    dek = AESGCM(old_kek).decrypt(wrap_nonce, wrapped_dek, old_key_id.encode("utf-8"))

    new_kid = keyring.active_key_id
    new_kek = keyring.keys[new_kid]
    new_wrap_nonce = os.urandom(12)
    new_wrapped_dek = AESGCM(new_kek).encrypt(new_wrap_nonce, dek, new_kid.encode("utf-8"))
    new_kid_bytes = new_kid.encode("utf-8")
    return (
        ENVELOPE_MAGIC
        + struct.pack(">B", len(new_kid_bytes))
        + new_kid_bytes
        + new_wrap_nonce
        + struct.pack(">H", len(new_wrapped_dek))
        + new_wrapped_dek
        + rest
    )
