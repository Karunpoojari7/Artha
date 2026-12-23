# ARTHA INTEL Provenance Integrity (Milestone 14.1)

- On creation, `origin_immutable` (`source_type`, `source_name`, `collected_at`) and `crypto_meta` (`fingerprint_scheme`, `hmac_key_id`, `value_encrypted_at_rest`, `aead_key_id`) are recorded in `provenance_json`.
- Lifecycle transitions (`UNDER_REVIEW`, `VERIFIED`, `REJECTED`, `EXPIRED`) and case linkages append to `verification_history` / `IntelIndicatorEvent` without mutating `source_type`, `source_name`, `collected_at`, or `first_observed_at`.
- `system_generated`, `analyst_submitted`, `synthetic_imported`, and `external_feed` sources remain strictly distinguishable.
