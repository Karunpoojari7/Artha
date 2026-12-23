# ARTHA Evidence Vault — Key Management & Rotation

## 1. Per-Environment Key Configuration
- **Development/Test**: Uses a local-only fallback KEK (`dev-k1`) when `ARTHA_ENV` is `development` or `test`.
- **Staging/Production**: `load_evidence_keyring()` raises `RuntimeError` if neither `ARTHA_EVIDENCE_KEYS_JSON` nor `ARTHA_EVIDENCE_MASTER_KEY` is provided. Keys are never hardcoded in source or committed to Git.

## 2. Key Rotation (`rotate_envelope_kek`)
1. Add the new KEK to `ARTHA_EVIDENCE_KEYS_JSON` (keeping the old KEK present for reading) and set `ARTHA_EVIDENCE_ACTIVE_KEY_ID` to the new key ID.
2. New uploads immediately seal DEKs under the new KEK.
3. Run `rotate_envelope_kek()` over existing `ARTHAENC1` files to re-wrap only the 32-byte DEK without re-encrypting bulk ciphertext or altering `sha256_hash`.
4. Remove the retired KEK once all envelopes have been rotated.

## 3. Backup & Restore Consistency
- Database backups (`artha_db.dump`), `.artha_evidence/` files, and KEK material (stored separately in a secret manager/KMS) are all required for complete recovery.
