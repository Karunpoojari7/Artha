# ARTHA Evidence Vault — Encryption at Rest Architecture

**Date:** 2026-12-23  
**Implementation:** `backend/app/modules/artha_response/evidence_crypto.py` & `evidence_store.py`

## 1. Envelope Encryption (`ARTHAENC1` / AES-256-GCM)
1. **Plaintext Integrity Digest**: Before sealing, `sha256(plaintext)` is recorded in `case_evidence.sha256_hash`.
2. **Per-File DEK**: `seal_evidence_envelope` generates a fresh 256-bit random Data Encryption Key (`os.urandom(32)`), encrypts the evidence bytes with `AES-256-GCM` and AAD `"{case_id}:{stored_filename}"` (preventing cross-case file swapping).
3. **KEK Wrapping**: The DEK is wrapped with the active Key Encryption Key (`KEK`) using `AES-256-GCM` and AAD `key_id`.
4. **Atomic Write**: Sealed bytes are written via `tempfile.mkstemp` + `os.fsync` + `os.replace`.
5. **Verification & Decryption**: `verify_and_read_evidence_file` unwraps the DEK, decrypts with AAD, and verifies `sha256(plaintext) == expected_sha256`. Any ciphertext/header tampering fails the GCM tag or SHA-256 check.

## 2. Production Roadmap (KMS)
- Current implementation uses local environment-configured KEKs (`ARTHA_EVIDENCE_KEYS_JSON` / `ARTHA_EVIDENCE_MASTER_KEY`) and **does not** claim live AWS/GCP/Azure KMS integration.
- Future production adapter will replace `AESGCM(kek)` wrap/unwrap calls with KMS `GenerateDataKey` / `Decrypt` APIs while keeping the `ARTHAENC1` envelope format intact.
