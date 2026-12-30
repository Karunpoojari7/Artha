# ARTHA Zero-Downtime Shadow Kit — Security Model

## 1. Trust Boundaries & Container Hardening
- **Non-Root Container:** Runs as `shadow` (`uid 10001`).
- **Read-Only Root & Input Mount:** `read_only: true`, `/app/local_data:ro`, `cap_drop: [ALL]`, `no-new-privileges:true`, localhost-only port `127.0.0.1:8090`.
- **Zero Production DB Access:** No PostgreSQL, Redis, or RabbitMQ credentials or network links.

## 2. Keyed HMAC-SHA-256 Pseudonymisation
- Uses `SHADOW_HASH_SECRET` (fail-closed if missing or `< 16` chars) + `SHADOW_HASH_KEY_VERSION` + `organization_id` tenant-scoped key derivation (`artha-shadow:{org}:{ver}`) to prevent cross-bank correlation.
- **Rotation Strategy:** Increment `SHADOW_HASH_KEY_VERSION` (e.g., `v2`) and supply a new `SHADOW_HASH_SECRET` per rotation window; pseudonyms carry their key version prefix (`v1_<hex>`).
- **Important:** Pseudonymisation is not anonymisation; protect `SHADOW_HASH_SECRET` as a high-sensitivity cryptographic key.

## 3. Authentication, RBAC & Path Containment
- Admin/operator endpoints require `Authorization: Bearer <token>` (`SHADOW_ADMIN_TOKEN` / `SHADOW_OPERATOR_TOKEN`), failing closed (`503`) if `SHADOW_ADMIN_TOKEN` is unset.
- Organization isolation (`X-Shadow-Org`) prevents operators from reading another bank's evaluation outputs (`403`).
- `resolve_safe_child_path` rejects `..`, slashes, and unsafe characters to block path traversal.

## 4. Future Webhook Security
- `app/security/webhook_security.py` implements HMAC-SHA-256 verification, 300s timestamp freshness, and replay-nonce tracking (`ReplayNonceStore`). It never forwards block/approve/reject commands.
