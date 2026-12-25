# Model 1 — Performance Report (Stage 09)

**Measurement Environment:** Local Windows host (`TestClient` + SQLite per-test DB, synthetic/mock provider).  
**Test:** `tests/test_scam_detection_stage09_qa.py::test_stage09_observed_latency_and_concurrency`

## Observed Timings
- **ML URL Baseline Inference (`score_url_ml`, 10 samples):** Mean `1.249 ms`
- **End-to-End URL Analysis API (`POST /v1/scam-analysis/url`, 10 requests including DB write + audit):**
  - Mean: `33.54 ms`
  - Max / P95 (10-sample window): `101.17 ms`
- **Concurrent History Reads (`GET /v1/scam-analysis/history`, 8 requests across 4 worker threads):** `8/8` returned `HTTP 200`.

> **Note:** These timings reflect local `TestClient` + SQLite execution, not production PostgreSQL/Redis load under multi-worker Uvicorn.
