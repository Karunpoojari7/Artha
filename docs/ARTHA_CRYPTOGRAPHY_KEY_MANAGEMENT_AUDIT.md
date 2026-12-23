# ARTHA Cryptography & Key Management Audit (Milestone 18)

- **Password Hashing:** `argon2-cffi` (Argon2id).
- **JWT & Refresh Tokens:** HS256 (`PyJWT`), 15-minute access TTL, hashed single-use refresh tokens with reuse detection.
- **Evidence Vault (`evidence_crypto.py`):** Envelope `AES-256-GCM` (`ARTHAENC1`) with DEK wrapping and `rekey` rotation.
- **INTEL (`crypto.py`):** Keyed `HMAC-SHA256` fingerprints + `AES-256-GCM` (`AEAD1:`) for `bank_account`, `phone`, `device` with multi-key rotation and AAD binding.
- **Production KMS Gap:** Local-dev/test fallback keys are strictly blocked in `staging`/`production`; production deployments must inject `ARTHA_EVIDENCE_KEYS`, `ARTHA_INTEL_HMAC_KEYS`, `ARTHA_INTEL_AEAD_KEYS`, and `ARTHA_JWT_SECRET_KEY` via an external KMS / secret manager (never stored in Git or DB backups).
