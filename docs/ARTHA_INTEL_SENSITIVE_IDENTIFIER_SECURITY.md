# ARTHA INTEL Sensitive Identifier Security (Milestone 14.1)

**Implementation:** `backend/app/modules/artha_intel/crypto.py` & `backend/app/modules/artha_intel/context_service.py`

---

## 1. Keyed HMAC-SHA256 Fingerprinting

- Replaced plain SHA-256 deduplication with keyed HMAC-SHA256 (`compute_keyed_fingerprint`) using `ARTHA_INTEL_HMAC_KEYS` and `ARTHA_INTEL_ACTIVE_KEY_ID` loaded from environment (dev fallback forbidden in `staging`/`production`).
- **Key Rotation & Backward Compatibility:** `all_candidate_fingerprints()` checks all configured HMAC key IDs plus `legacy_sha256_fingerprint()` so existing Milestone 14 records remain deduplicated and searchable across key rotations without re-exposing plaintext.

## 2. Authenticated Encryption at Rest (AES-256-GCM)

- Sensitive indicator types (`bank_account`, `phone`, `device`) are encrypted at rest via `AESGCM` (`encrypt_sensitive_indicator_value`) with AAD bound to `f"{owner_user_id}:{indicator_type}"`, storing `AEAD1:<key_id>:<b64_nonce_ct>` in `intel_indicators.indicator_value`.
- `rekey_sensitive_indicator_value()` supports zero-downtime AEAD key rotation; `decrypt_sensitive_indicator_value()` passes through legacy plaintext records gracefully and raises `ValueError` on `InvalidTag` tampering.
- Masked `protected_value` (`****3322`, `+91****10`) is used in all list, search, and UI responses.
