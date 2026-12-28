# ARTHA Model 2 — Transaction Anomaly Detection & Intelligence

## 1. Overview
Model 2 (`artha_anomaly_detection`, `statistical_behavioral_v1`, `m2-1.0.0`) identifies behavioural deviations by comparing authorized ARTHA CONNECT transactions against an individual's strictly causal historical baseline.

## 2. Core Guardrails
- **Non-Fraud Semantics:** Behavioural anomalies are signals for review and **never** represent confirmed fraud.
- **No Safety Guarantees:** `NORMAL` (and Model 1's `NO_KNOWN_THREATS_DETECTED`) are not guarantees of safety.
- **Causal & Isolated Baselines:** Target and future transactions are strictly excluded (`is_causal_prior_transaction`), equal timestamps use deterministic UUID tie-breaking, and user-wide baselines aggregate only active accounts belonging to the authenticated user.
- **Audited Feedback Only:** Feedback (`expected_activity`, `suspicious`, `incorrect_context`) is stored for audit review and never auto-tunes detection rules.
- **Experimental ML Disabled:** Isolation Forest remains isolated to Stage 3 benchmarking and is disabled in production serving.

## 3. API Endpoints (`/v1/anomalies`)
- `GET /v1/anomalies/health`
- `POST /v1/anomalies/analyze`
- `GET /v1/anomalies/baseline`
- `POST /v1/anomalies/baseline/refresh`
- `GET /v1/anomalies/history`
- `GET /v1/anomalies/{analysis_id}`
- `POST /v1/anomalies/{analysis_id}/feedback`

## 4. Six Detection Categories
1. `amount` — Personal median, MAD z-score, and P90 deviations.
2. `frequency` — 15m/1h burst clustering and 24h velocity spikes.
3. `beneficiary` — First-seen recipients and repeated 24h new-beneficiary transfers.
4. `timing` — Late-night IST and outside-personal-hours activity.
5. `behavioral` — Unfamiliar payment channels vs. personal baseline.
6. `relationship` — Rapid pass-through inflows/debits and fan-out/concentration patterns.

## 5. Seven-View UI (Next.js & Flutter)
Implemented in `apps/web/src/app/anomalies/page.tsx` and `apps/mobile/lib/screens/anomaly_tab_view.dart` using ARTHA Ocean Breeze v2.0:
1. Intelligence Overview
2. Transaction Investigation
3. Behavioural Profile
4. Six-Factor Analysis
5. Transaction Timeline
6. Risk & Recommendations
7. Feedback Centre
