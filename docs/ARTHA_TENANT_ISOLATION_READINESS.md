# ARTHA Tenant Isolation Readiness (Milestone 16)

**Reference:** `ADR-012` & `docs/ARTHA_MULTI_TENANCY_ARCHITECTURE.md`

---

## 1. Current Isolation Boundary

- All user-owned tables (`financial_connections`, `risk_assessments`, `trace_entities`, `alerts`, `investigation_cases`, `intel_indicators`) enforce server-side `user_id` / `owner_user_id` ownership and RBAC via `enforce_ownership()`.

## 2. PostgreSQL Multi-Organization & RLS Migration Path

1. Introduce `organizations` and `organization_memberships` (`user_id`, `organization_id`, `role`).
2. Add nullable `organization_id` -> backfill -> `NOT NULL` + composite `(organization_id, id)` indexes.
3. Enforce transaction-scoped tenant context via `SET LOCAL app.current_org_id = :org_id` in `get_db()`.
4. Enable PostgreSQL Row-Level Security (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) with `USING (organization_id = current_setting('app.current_org_id', true)::uuid)` policies under least-privilege role `artha_app`.

*Multi-tenancy and RLS have NOT been silently enabled without a reviewed migration plan.*
