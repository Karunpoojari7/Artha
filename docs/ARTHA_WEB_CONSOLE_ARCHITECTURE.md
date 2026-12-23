# ARTHA Web Analyst Console — Architecture

**Stack:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, Lucide Icons, Vitest + React Testing Library.  
**Theme:** Enterprise Light Theme (Deep Navy `#0F172A`, Restrained Blue `#1D4ED8`, Crisp White `#FFFFFF`, Neutral Slate `#F8FAFC` / `#E2E8F0`).

## 1. Security & Session Model
- **Zero Persistent Token Storage:** Access tokens and user session state are held **in-memory only** inside React `AuthContext` (never `localStorage`, `document.cookie`, or `console.log`). Refresh tokens are never persisted in browser storage.
- **Server-Side Authorization:** Frontend role checks (`customer` vs `analyst`/`admin`) control navigation visibility only; all security boundaries are enforced by the FastAPI backend (`ARTHA GUARD`).
- **Safe Rendering & Formatting:** User-provided notes, descriptions, and filenames are rendered via React's default XSS-safe JSX escaping (no `dangerouslySetInnerHTML`). All monetary values are formatted from integer paise (`BIGINT`) using `Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" })`.

## 2. Module-to-Page Mapping
- `/` — Overview Dashboard (`ARTHA ALERT` metrics/trends, `ARTHA RESPONSE` cases)
- `/login` — Authentication (`ARTHA GUARD` `/v1/auth/login`)
- `/alerts` — Alert Queue, Correlation, Lifecycle, Assignment, Escalation, Comments & Notifications (`ARTHA ALERT`)
- `/cases` — Investigation Case Workspace, Evidence Vault, Chain of Custody, Findings & 1930 Report (`ARTHA RESPONSE`)
- `/transactions` — Financial Transaction Explorer (`ARTHA CONNECT`)
- `/trace` — Interactive SVG Relationship Graph & Forward/Backward Money-Trail Tracer (`ARTHA TRACE`)
- `/sentinel` — Risk Assessments, Rule Findings & Analyst-Only Model Governance (`ARTHA SENTINEL`)
- `/connect` — Financial Connections, Consents, CSV Preview/Import & Synthetic Generator (`ARTHA CONNECT`)
