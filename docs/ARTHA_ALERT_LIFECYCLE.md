# ARTHA ALERT — Lifecycle & Permissions

## 1. State Machine
- `NEW` → `ACKNOWLEDGED`, `IN_REVIEW`, `ESCALATED`
- `ACKNOWLEDGED` → `IN_REVIEW`, `ESCALATED`, `RESOLVED`, `DISMISSED`
- `IN_REVIEW` → `ESCALATED`, `RESOLVED`, `DISMISSED`
- `ESCALATED` → `IN_REVIEW`, `RESOLVED`, `DISMISSED`
- `RESOLVED` → `IN_REVIEW` (reopening explicitly supported with documented reason)
- `DISMISSED` → `IN_REVIEW` (reopening explicitly supported with documented reason)

## 2. Role Permissions
- **Customer:** View own alerts, acknowledge own alerts, add public comments on own alerts, manage own in-app notifications.
- **Analyst / Admin:** Transition lifecycle states, assign/reassign to active `analyst`/`admin` accounts, add internal investigation notes (`is_internal=true`), escalate alerts, and view operational dashboard metrics.
- **Admin:** Configure alert policies (`PUT /v1/alerts/policies/{policy_key}`).
