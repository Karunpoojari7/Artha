# ARTHA INTEL Authorization & Concurrency Review (Milestone 14.1)

**Test Suite:** `tests/test_artha_intel_security_hardening.py` & `tests/test_artha_intel_context.py`

---

## 1. Verified Controls

- **RBAC:** Customers cannot `VERIFIED`/`REJECTED`/`EXPIRED` indicators (`403 FORBIDDEN`) and remain read-only on mobile.
- **Cross-User / Cross-Case Isolation:** Accessing another user's indicator or case indicators returns `403 FORBIDDEN`.
- **Concurrency & Duplicate Protection:** `expected_current_status` mismatch and conditional `UPDATE ... WHERE id = :id AND verification_status = :prev` (`rowcount == 1`) prevent lost updates (`409 CONCURRENT_LIFECYCLE_CONFLICT`), while duplicate same-status transitions return `409 INVALID_LIFECYCLE_TRANSITION`.
- **Audit Completeness:** All lifecycle changes emit `intel.indicator_lifecycle_changed` `AuditEvent`s.
