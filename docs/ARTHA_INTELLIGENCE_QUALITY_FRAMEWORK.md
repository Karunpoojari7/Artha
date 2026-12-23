# ARTHA Intelligence Quality Framework (Milestone 15)

Every provider observation (`InfraLookupResult`) preserves:
- `provider_name` / `provider_id` and `provider_ref`
- `source_type` (`synthetic_imported`, `external_feed`, etc.)
- `source_reliability` (`A_reliable`, `B_usually_reliable`, `C_fairly_reliable`, `D_not_usually_reliable`)
- `collected_at`, `observed_at`, `expires_at`, and `is_stale`
- `confidence_level` (`low`, `medium`, `high`)
- `epistemic_class` (`unverified_intel` / `derived_indicator` — never automatically promoted to `analyst_confirmed`)
- Explicit `caveat` separating investigative context from proof of criminal activity or common ownership.
