# Cryptography & Key Management Architecture

This document summarizes ARTHA's cryptographic primitives, key rotation mechanisms, and production KMS requirements.

---

## 1. Cryptographic Inventory

| Domain | Algorithm / Construction | Implementation Focus | Key / Secret Source |
| --- | --- | --- | --- |
| **User Passwords** | **Argon2id** (`argon2-cffi`) | Salted password hashing in `artha_guard` | Per-password random salt |
| **Access Tokens** | **JWT HS256** (`PyJWT`) | 15-minute TTL; `alg=none` rejected | `ARTHA_JWT_SECRET_KEY` |
| **Refresh Tokens** | Cryptographic random token, **hashed at rest** | Single-use rotation + reuse detection | Server-side DB hash |
| **Evidence Vault** | Envelope **AES-256-GCM** (`ARTHAENC1`) + **SHA-256** | Per-evidence DEK wrapped by KEK; `SHA-256` over exact stored bytes | `ARTHA_EVIDENCE_KEYS` |
| **INTEL Fingerprints** | Keyed **HMAC-SHA256** | Deterministic deduplication of sensitive `bank_account`, `phone`, `device` indicators without exposing raw values | `ARTHA_INTEL_HMAC_KEYS` |
| **INTEL At-Rest Values** | **AES-256-GCM** (`AEAD1:`) with AAD binding | Authenticated encryption of sensitive indicator payloads | `ARTHA_INTEL_AEAD_KEYS` |

## 2. Key Rotation & Operational Rules

- **Multi-key rotation:** Both `ARTHA_EVIDENCE_KEYS` (`rekey` workflow) and `ARTHA_INTEL_HMAC_KEYS` / `ARTHA_INTEL_AEAD_KEYS` are designed to support key rotation without losing lookup or decryption continuity for historical records.
- **No dev fallbacks in production:** Local-dev/test fallback keys are strictly blocked when running in `staging` or `production` environments.
- **External KMS requirement:** Production deployments must inject all keys via an external KMS or secret manager (never committed to Git, baked into Docker images, or stored alongside PostgreSQL backups).
- **Backup key custody:** Restoring an encrypted Evidence Vault or INTEL database backup requires separate, access-controlled recovery of the corresponding KEK/AEAD keys.
