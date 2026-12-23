# ARTHA Web Analyst Console — Security Architecture & Controls

## 1. Session & Token Handling
- **In-Memory Only**: `AuthProvider` (`apps/web/src/lib/auth-context.tsx`) holds `accessToken`, `refreshToken`, and `user` solely in React state.
- **Zero Persistent Token Storage**: Tokens and credentials are never written to `localStorage`, `sessionStorage`, or non-HttpOnly cookies.
- **Logout**: `POST /v1/auth/logout` revokes the refresh token server-side and clears in-memory state.
- **Safe Logging**: `apiRequest` never logs authorization headers, credentials, or sensitive financial payloads.

## 2. Authorization & RBAC Boundary
- **Frontend Role Gating**: UI controls such as SENTINEL model training/activation, alert assignment/escalation, and internal case notes are hidden for `customer` roles.
- **Backend Enforcement**: Frontend gating is strictly a UX convenience; every API call sends the bearer token and relies on ARTHA GUARD, ownership checks, and server-side RBAC.

## 3. XSS & Input Safety
- All API-sourced text (alert titles, case descriptions, filenames, comments, findings, transaction counterparties) is rendered via React's default JSX text escaping—`dangerouslySetInnerHTML` is never used.
- Monetary values are converted from integer paise (`amount_minor`) via `Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" })` without floating-point arithmetic in business logic.
- Error states render sanitized backend messages and never expose stack traces or internal filesystem paths.

## 4. Analytical Integrity Guardrails
- SENTINEL displays an explicit notice that risk scores are advisory heuristic indicators and not calibrated probabilities of fraud.
- TRACE displays an explicit notice that graph relationships (confirmed or inferred) are investigative leads and do not prove criminal activity.
- Dashboard metrics never fall back to fabricated numbers when backend endpoints are unavailable.
