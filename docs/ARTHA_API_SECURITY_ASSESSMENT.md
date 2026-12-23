# ARTHA API Security Assessment (Milestone 18)

**Test Evidence:** `tests/test_security_assurance_m18.py`, `tests/test_enterprise_security.py`, `tests/test_artha_*_security.py`

- **BOLA / IDOR & BFLA:** All endpoints enforce `enforce_ownership()` and `require_roles()`; cross-user access returns `403`.
- **Mass Assignment:** Pydantic `ConfigDict(extra="forbid")` rejects injected `role="admin"` (`422`).
- **Injection & Traversal:** Parameterized SQLAlchemy queries neutralize SQLi (`' OR 1=1 --`); `Path(...).name` + server-generated filenames prevent path traversal.
- **SSRF & Rate Limiting:** Provider endpoints allowlist HTTPS + public DNS IPs only; `login`, `register`, and `refresh` enforce `DistributedRateLimiter` keyed on `request.client.host` (resistant to `X-Forwarded-For` spoofing).
- **Security Headers:** `SecurityHeadersMiddleware` emits `X-Content-Type-Options: nosniff` and `X-Frame-Options: DENY`; health checks never leak DSNs.
