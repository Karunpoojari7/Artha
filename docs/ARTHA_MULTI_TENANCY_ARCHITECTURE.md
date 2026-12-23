# ARTHA Multi-Organization Tenant Architecture & ADR-012

**Date:** 2026-12-23  
**Status:** Proposed (Not Yet Migrated — Pending Architectural Approval)

## 1. ADR-012: Institutional Multi-Tenancy Model
- **Context**: Milestones 1–11 use a user-scoped ownership model (`user_id` / `owner_user_id`), where `analyst`/`admin` users can access cross-user alerts/cases/intel. Institutional pilots with multiple banks or fintechs require strict tenant isolation.
- **Decision**: Introduce an explicit `organizations` + `organization_memberships` model with dual enforcement:
  1. **Application-Layer Scoping**: `TenantContext` derived server-side from authenticated JWT + `organization_memberships` (never client-supplied `org_id`).
  2. **PostgreSQL Row-Level Security (RLS)**: `SET LOCAL app.current_org_id = '<uuid>'` per transaction on PostgreSQL, providing defense-in-depth alongside SQLAlchemy filters.

## 2. Proposed Tables & Columns
- `organizations (id, slug, name, status, created_at)`
- `organization_memberships (id, org_id, user_id, org_role [member, analyst, supervisor, org_admin], status)`
- Add nullable-then-backfilled `org_id` FK (`organizations.id`) to: `financial_connections`, `bank_accounts`, `consents`, `transactions`, `risk_assessments`, `trace_entities`, `trace_relationships`, `alerts`, `investigation_cases`, `case_evidence`, `intel_analyses`, `intel_findings`, and `audit_events`.

## 3. Migration & Backward-Compatibility Plan
1. **Step 1 (Additive)**: Create `organizations` + `organization_memberships` and add nullable `org_id` columns + indexes.
2. **Step 2 (Backfill)**: Create a default `artha-default-org` for existing synthetic/dev records and backfill `org_id`.
3. **Step 3 (Enforce)**: Make `org_id` `NOT NULL`, enable PostgreSQL RLS policies, and enforce `org_id == actor_org_id` in all services.
