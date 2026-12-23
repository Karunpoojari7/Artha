# ARTHA RESPONSE — Evidence Vault & Chain of Custody

- **Upload Security:** Enforces 10 MB limit via 64 KB streaming chunks (`413`), allowed MIME/extension pairs (`.png`, `.jpg`, `.jpeg`, `.pdf`, `.txt`, `.csv`, `.json`), magic-byte + PDF `%%EOF` + active-PDF-action checks, symlink/traversal guards, atomic `tempfile` + `os.replace` writes, orphaned-file cleanup on DB rollback, and sanitized `Content-Disposition: attachment` downloads (`internal` evidence blocked for non-investigators).
- **Integrity:** Computes SHA-256 on upload and verifies SHA-256 on retrieval and report generation. Hashing proves integrity relative to the recorded digest (not legal authenticity).
- **Chain of Custody:** Append-only `evidence_custody_events` recording `collected`, `registered`, `integrity_verified`, `integrity_failed`, `accessed`, `transferred`, `legal_hold`, `released` with actor, timestamp, reason, SHA-256 hash, and `correlation_id`.
- **PostgreSQL Verification Status:** Pending live PostgreSQL execution (Docker Desktop daemon stopped on host; verified on isolated SQLite).
