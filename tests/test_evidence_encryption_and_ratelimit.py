"""Tests for AEAD evidence encryption, key rotation, tampering, and concurrent rate limiting."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.core.errors import ArthaError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.modules.artha_response.evidence_crypto import (
    ENVELOPE_MAGIC,
    EvidenceKeyRing,
    load_evidence_keyring,
    open_evidence_envelope,
    rotate_envelope_kek,
)
from app.modules.artha_response.evidence_store import (
    validate_and_store_evidence_file,
    verify_and_read_evidence_file,
)


def test_evidence_encryption_at_rest_and_tamper_detection(tmp_path: Path) -> None:
    case_id = uuid.uuid4()
    plaintext = b"Synthetic confidential bank statement note for ARTHA vault."
    _, stored_name, _, size_bytes, sha256_hex = validate_and_store_evidence_file(
        case_id=case_id,
        original_filename="vault_note.txt",
        content_type="text/plain",
        content=plaintext,
        storage_root=tmp_path,
    )
    assert size_bytes == len(plaintext)

    disk_path = tmp_path / str(case_id) / stored_name
    raw_disk = disk_path.read_bytes()
    assert raw_disk.startswith(ENVELOPE_MAGIC)
    assert plaintext not in raw_disk  # Plaintext never written unencrypted to disk

    ok, decrypted, actual_sha = verify_and_read_evidence_file(
        case_id=case_id,
        stored_filename=stored_name,
        expected_sha256=sha256_hex,
        storage_root=tmp_path,
    )
    assert ok is True
    assert decrypted == plaintext
    assert actual_sha == sha256_hex

    # Tamper 1 byte in ciphertext -> GCM tag fails
    tampered = bytearray(raw_disk)
    tampered[-1] ^= 0xFF
    disk_path.write_bytes(bytes(tampered))
    ok_bad, dec_bad, _ = verify_and_read_evidence_file(
        case_id=case_id,
        stored_filename=stored_name,
        expected_sha256=sha256_hex,
        storage_root=tmp_path,
    )
    assert ok_bad is False
    assert dec_bad is None


def test_evidence_key_rotation_and_prod_key_requirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARTHA_ENV", "production")
    monkeypatch.delenv("ARTHA_EVIDENCE_KEYS_JSON", raising=False)
    monkeypatch.delenv("ARTHA_EVIDENCE_MASTER_KEY", raising=False)
    with pytest.raises(RuntimeError):
        load_evidence_keyring()

    monkeypatch.setenv(
        "ARTHA_EVIDENCE_KEYS_JSON",
        '{"k1":"first-prod-key-secret-32-chars!!","k2":"second-prod-key-secret-32-chars!"}',
    )
    monkeypatch.setenv("ARTHA_EVIDENCE_ACTIVE_KEY_ID", "k1")

    case_id = uuid.uuid4()
    plaintext = b"Rotate me safely."
    _, stored_name, _, _, sha_hex = validate_and_store_evidence_file(
        case_id=case_id,
        original_filename="rotate.txt",
        content_type="text/plain",
        content=plaintext,
        storage_root=tmp_path,
    )
    disk_path = tmp_path / str(case_id) / stored_name
    old_blob = disk_path.read_bytes()

    # Rotate KEK from k1 -> k2
    monkeypatch.setenv("ARTHA_EVIDENCE_ACTIVE_KEY_ID", "k2")
    kr_both = load_evidence_keyring()
    rotated_blob = rotate_envelope_kek(old_blob, keyring=kr_both)
    disk_path.write_bytes(rotated_blob)

    # Verify readable using ONLY k2 (k1 retired)
    kr_only_k2 = EvidenceKeyRing(active_key_id="k2", keys={"k2": kr_both.keys["k2"]})
    ok, opened = open_evidence_envelope(
        rotated_blob, aad=f"{case_id}:{stored_name}".encode(), keyring=kr_only_k2
    )
    assert ok is True
    assert opened == plaintext

    ok_verify, dec_verify, _ = verify_and_read_evidence_file(
        case_id=case_id,
        stored_filename=stored_name,
        expected_sha256=sha_hex,
        storage_root=tmp_path,
    )
    assert ok_verify is True
    assert dec_verify == plaintext


def test_concurrent_rate_limiter_enforcement() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)
    results: list[str] = []

    def _hit(_i: int) -> str:
        try:
            limiter.check("shared-key")
            return "ok"
        except ArthaError:
            return "429"

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_hit, range(12)))

    assert results.count("ok") == 5
    assert results.count("429") == 7
