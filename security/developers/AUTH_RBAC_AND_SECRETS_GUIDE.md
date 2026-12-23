# Authentication, RBAC & Secrets Management Guide

This guide explains how developers configure and interact with ARTHA's authentication, authorization, rate limiting, and cryptographic key management.

---

## 1. Authentication & Token Lifecycle (`artha_guard`)

- **Password Hashing:** Passwords are hashed using `argon2-cffi` (**Argon2id**). Never store or log plaintext passwords.
- **Access Tokens:** Signed **JWT (`HS256`)** via `PyJWT` with a short TTL (15 minutes documented). `alg=none` and unexpected algorithms must be rejected.
- **Refresh Tokens:** Stored hashed on the server as single-use rotating tokens with **reuse detection**. Replaying a previously rotated refresh token revokes the token family/session.
- **Account Status Checks:** Disabled or revoked accounts must be denied on both login and token refresh/protected endpoints.

## 2. Rate Limiting

- Authentication endpoints (`/v1/auth/login`, `/v1/auth/register`, `/v1/auth/refresh`) are protected by `DistributedRateLimiter` keyed on `request.client.host` (not spoofable `X-Forwarded-For` headers unless behind a verified trusted proxy).
- **Multi-worker requirement:** In-memory fallback rate limiting is only suitable for single-process local development. Staging/production deployments with multiple workers **must** configure `ARTHA_REDIS_URL` so rate limits are shared across workers.

## 3. Environment Variables & Cryptographic Keys

ARTHA separates local-development convenience from staging/production enforcement:

| Variable | Purpose | Staging / Production Rule |
| --- | --- | --- |
| `ARTHA_JWT_SECRET_KEY` | Signs/verifies HS256 JWTs | **Required** from external KMS / secret manager; fallback blocked outside dev/test |
| `ARTHA_EVIDENCE_KEYS` | Keyring for Evidence Vault `AES-256-GCM` DEK wrapping (`ARTHAENC1`) | **Required** from KMS / secret manager; supports `rekey` rotation |
| `ARTHA_INTEL_HMAC_KEYS` | Keyed `HMAC-SHA256` fingerprints for sensitive INTEL indicators | **Required** from KMS / secret manager; supports multi-key rotation |
| `ARTHA_INTEL_AEAD_KEYS` | `AES-256-GCM` (`AEAD1:`) encryption for sensitive INTEL values | **Required** from KMS / secret manager; supports AAD binding & rotation |
| `ARTHA_REDIS_URL` | Redis backend for `DistributedRateLimiter` | Required for multi-worker deployments |

### Developer Rules for Secrets
1. **Never commit `.env` files, private keys, or test credentials** into Git. Use `.env.example` as the template.
2. **Never hardcode fallback keys** in application code for `staging` or `production` environments.
3. **Never store encryption keys inside database backups** alongside encrypted evidence or INTEL records.
