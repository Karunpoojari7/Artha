# ARTHA RESPONSE — Evidence Vault & Chain of Custody

- **Upload Security:** Validates max 10 MB size, allowed MIME/extension pairs (`.png`, `.jpg`, `.jpeg`, `.pdf`, `.txt`, `.csv`, `.json`), magic-byte signatures, rejects executables/scripts, assigns server-side UUID filenames, and serves downloads with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`.
- **Integrity:** Computes SHA-256 on upload and verifies SHA-256 on retrieval and report generation. Hashing proves integrity relative to the recorded digest (not legal authenticity).
- **Chain of Custody:** Append-only `evidence_custody_events` recording `collected`, `registered`, `integrity_verified`, `integrity_failed`, `accessed`, `transferred`, `legal_hold`, `released` with actor, timestamp, reason, SHA-256 hash, and `correlation_id`.
- **PostgreSQL Verification Status:** Pending live PostgreSQL execution (Docker Desktop daemon stopped on host; verified on isolated SQLite).
