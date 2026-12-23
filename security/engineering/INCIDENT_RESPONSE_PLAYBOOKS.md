# ARTHA Incident Response Playbooks

Actionable response procedures for security incidents affecting ARTHA deployments.

---

## Playbook 1: Account Compromise
1. **Detect & Triage:** Inspect `AuditEvent` records by `actor_id` and `correlation_id` for anomalous logins, refresh-token reuse alerts, or mass exports.
2. **Contain:** Set `user.status` to `"disabled"` (blocks `get_current_user` immediately) and revoke active refresh tokens in the database.
3. **Eradicate & Recover:** Force password reset (Argon2id), issue fresh credentials, and review any alert/case/INTEL actions performed during the compromise window.

## Playbook 2: Leaked Credentials or API Tokens
1. **Contain:** Identify the leaked secret (`ARTHA_JWT_SECRET_KEY`, provider API key, DB credential, or user token). Immediately disable affected user accounts or rotate the provider credential.
2. **Rotate:** Update `ARTHA_JWT_SECRET_KEY` via KMS (invalidates all active access tokens) and rotate DB/Redis passwords in the secret manager.
3. **Verify:** Confirm old credentials fail (`401`) and audit logs show no unauthorized post-rotation access.

## Playbook 3: Encryption-Key Compromise (`ARTHAENC1` / `AEAD1:` / `HMAC`)
1. **Assess Scope:** Determine which keyring was exposed (`ARTHA_EVIDENCE_KEYS_JSON`, `ARTHA_INTEL_AEAD_KEYS`, or `ARTHA_INTEL_HMAC_KEYS`).
2. **Rotate & Rekey:**
   - Add a new active key ID (`ARTHA_EVIDENCE_ACTIVE_KEY_ID` / `ARTHA_INTEL_*_ACTIVE_KEY_ID`) in KMS.
   - Run the Evidence Vault `rekey` workflow to re-wrap DEKs under the new KEK; re-encrypt/re-fingerprint affected INTEL records.
   - Remove the compromised key ID once all active records are rekeyed.
3. **Preserve Forensics:** Snapshot affected storage and `AuditEvent` logs before cleanup.

## Playbook 4: Evidence Tampering
1. **Detect:** Evidence verification detects `SHA-256` mismatch or `AES-256-GCM` `InvalidTag` (`open_evidence_envelope` returns `(False, None)`).
2. **Contain:** Freeze the affected case/evidence item, preserve the tampered file and filesystem metadata (`stat`, permissions), and restrict access to `.artha_evidence`.
3. **Recover:** Restore the verified ciphertext from the latest checksummed backup (`pg_dump -Fc` + evidence archive) using the separate KMS key recovery procedure, and document the custody break in the case timeline.

## Playbook 5: Sensitive Data Exposure / Log Leakage
1. **Contain:** Identify the exposed endpoint, log sink, or export file. Disable the leaking route or revoke shared artifacts immediately.
2. **Assess:** Check whether `RedactingJsonFormatter` failed to mask a new secret/account pattern; update `_SENSITIVE_PATTERNS` in `backend/app/core/logging.py`.
3. **Notify:** Follow institutional DPDP Act 2023 / CERT-In 6-hour incident reporting assessment if real personal data were ever involved.

## Playbook 6: Infrastructure / Container Compromise
1. **Contain:** Isolate the affected host/container network, stop the compromised service, and revoke DB (`artha_app`) and Redis credentials.
2. **Investigate:** Capture volatile container logs, inspect `docker-compose.yml` image digests, and verify non-root `artha` user boundaries were not bypassed.
3. **Rebuild:** Redeploy from clean, pinned container images (`postgres:16-alpine`, `redis:7-alpine`) and restore database/evidence from verified `SHA-256` backups.
