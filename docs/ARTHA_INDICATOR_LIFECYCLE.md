# ARTHA Indicator Lifecycle Specification (Milestone 14)

**Service:** `transition_indicator_lifecycle` in `backend/app/modules/artha_intel/context_service.py`

---

## 1. Controlled States & Transitions

- `NEW` $\to$ `UNDER_REVIEW`, `VERIFIED`, `REJECTED`, `EXPIRED`
- `UNDER_REVIEW` $\to$ `VERIFIED`, `REJECTED`, `EXPIRED`
- `VERIFIED` $\to$ `UNDER_REVIEW`, `REJECTED`, `EXPIRED`
- `REJECTED` $\to$ `UNDER_REVIEW`, `EXPIRED`
- `EXPIRED` $\to$ `UNDER_REVIEW`

## 2. Authorization & Audit Controls

- **RBAC:** Only `analyst` and `admin` roles may transition an indicator to `VERIFIED`, `REJECTED`, or `EXPIRED` (customers receive `403 FORBIDDEN`).
- **Ownership:** Non-privileged users are scoped strictly to `owner_user_id == actor.id`.
- **Audit:** Every transition appends an `IntelIndicatorEvent` and an `AuditEvent` (`intel.indicator_lifecycle_changed`).
