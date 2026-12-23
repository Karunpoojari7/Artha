# ARTHA INTEL — API Specification (`/v1/intel`)

All endpoints require ARTHA GUARD Bearer authentication.

| Method & Path | Role | Purpose |
|---|---|---|
| `POST /v1/intel/analyze` | Authenticated (cross-user `target_user_id` requires `analyst`/`admin`) | Run bounded analysis (`window_days` 1–365, `max_transactions` 1–5000) |
| `GET /v1/intel/overview` | Authenticated (scoped) | Overview metrics, unreviewed count, latest analysis |
| `GET /v1/intel/findings` | Authenticated (scoped) | Filterable list (`pattern_code`, `review_status`, `min_score`) |
| `GET /v1/intel/findings/{id}` | Owner / `analyst` / `admin` | Detailed finding with correlations, recommendations, review events |
| `POST /v1/intel/findings/{id}/review` | `analyst` / `admin` | Mark `RELEVANT`/`NOT_RELEVANT`, record observation, link alert/case |
| `GET /v1/intel/network` | Authenticated | Network concentration & `OBSERVED`/`INFERRED`/`HYPOTHESIS` tiers |
| `GET /v1/intel/entities/{id}` | Owner / `analyst` / `admin` | Entity intelligence summary |
| `GET /v1/intel/transactions/{id}` | Owner / `analyst` / `admin` | Transaction-level intelligence matches |
| `GET /v1/intel/correlations` | Authenticated (scoped) | Correlated cross-module signals |
| `GET /v1/intel/recommendations` | Authenticated (scoped) | Prioritized investigative recommendations |
| `GET /v1/intel/history` | Authenticated (scoped) | Historical `IntelAnalysis` runs |
