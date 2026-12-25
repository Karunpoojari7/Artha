# Model 1 — Explainability Design (`explainer.py`)

## 1. Fixed Evidence Templates
Every `ScamScanResponse` uses deterministic templates (`build_explanation_and_actions`, `build_uncertainty_statement`) to communicate:
1. **What was detected:** `risk_level`, `risk_score`, `scam_category`.
2. **Which evidence supports it:** Prioritized `indicators` and `reason_codes`.
3. **Why it matters:** Plain-language rationale linking indicators to phishing/impersonation/credential-theft risk.
4. **What the user should do next:** Ordered `recommended_actions` (e.g., `DO_NOT_INTERACT`, `VERIFY_OFFICIAL_CHANNEL`, `REPORT_CYBERCRIME`).
5. **What the engine cannot determine:** Explicit `uncertainty_statement` noting offline-only URL inspection, any degraded provider/ML status, and that absence of a match does not prove safety.

No LLM is used in Model 1 explanations; if an optional plain-language LLM formatter is ever added later, it must never invent indicators or alter the risk verdict.
